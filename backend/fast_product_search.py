"""Title and SKU product search.

Replaces the weighted scan of post content and per-word taxonomy EXISTS
checks. Matching is substring LIKE on the product title and the `_sku`
meta value, plus an exact SKU equality when the query looks like a code.

Description, excerpt, category, tag, brand taxonomy, and attribute text
are not searched. Callers that need a generation ("iphone 16") still
require that generation in the title via the existing regexp helper.

SQL values are bound parameters. Table names are checked as identifiers
before they are interpolated.
"""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any, Optional

logger = logging.getLogger(__name__)

_IDENT = re.compile(r"^[A-Za-z0-9_]+$")
_SKU_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")


def _ident(name: str) -> str:
    if not _IDENT.fullmatch(name or ""):
        raise ValueError("unsafe table identifier")
    return name


def _patterns(terms: list[str], *, limit: int) -> list[str]:
    from weighted_search import like_pattern

    out: list[str] = []
    seen: set[str] = set()
    for term in terms:
        pat = like_pattern(term)
        if not pat or pat == "%" or pat in seen:
            continue
        seen.add(pat)
        out.append(pat)
        if len(out) >= limit:
            break
    return out


def exact_sku_code(q: str) -> Optional[str]:
    """A single token that contains a digit, safe to compare with `_sku`."""
    raw = (q or "").strip()
    if not raw or not _SKU_CODE.fullmatch(raw):
        return None
    if not re.search(r"\d", raw):
        return None
    return raw


def build_sku_lookup_sql(postmeta: str, code: str) -> tuple[str, list[Any]]:
    """Indexed SKU lookup. `code` must already match exact_sku_code()."""
    meta_t = _ident(postmeta)
    sql = (
        f"SELECT post_id AS id FROM `{meta_t}` "
        "WHERE meta_key=%s AND (meta_value=%s OR meta_value LIKE %s) LIMIT 24"
    )
    return sql, ["_sku", code, f"%{code}%"]


def build_title_sku_sql(
    *,
    posts: str,
    postmeta: str,
    match_patterns: list[str],
    score_patterns: list[str],
    phrase_pattern: Optional[str],
    required_regexes: list[str],
    min_price: Optional[float],
    max_price: Optional[float],
    in_stock: Optional[bool],
    exclude_sql: str,
    limit: int,
    offset: int,
) -> tuple[str, list[Any], str, list[Any]]:
    """Title search only. SKU lookups are a separate statement.

    Joining `_sku` into this scan made MySQL walk the whole posts table.
    Title predicates can use the existing type/status index.
    """
    from weighted_search import WEIGHT_MULTI_TOKEN_BONUS, WEIGHT_NAME, WEIGHT_PHRASE_BONUS

    posts_t = _ident(posts)
    if not match_patterns:
        raise ValueError("empty search")

    match_sql = "(" + " OR ".join(["p.post_title LIKE %s"] * len(match_patterns)) + ")"
    match_params: list[Any] = list(match_patterns)

    score_parts: list[str] = []
    score_params: list[Any] = []
    if phrase_pattern:
        score_parts.append(
            f"(CASE WHEN p.post_title LIKE %s THEN {int(WEIGHT_PHRASE_BONUS + WEIGHT_NAME)} ELSE 0 END)"
        )
        score_params.append(phrase_pattern)
    for pat in score_patterns:
        score_parts.append(f"(CASE WHEN p.post_title LIKE %s THEN {int(WEIGHT_NAME)} ELSE 0 END)")
        score_params.append(pat)
    if len(score_patterns) > 1:
        hit = " + ".join(
            ["(CASE WHEN p.post_title LIKE %s THEN 1 ELSE 0 END)"] * len(score_patterns)
        )
        score_parts.append(
            f"(CASE WHEN ({hit}) > 1 THEN (({hit}) - 1) * {int(WEIGHT_MULTI_TOKEN_BONUS)} ELSE 0 END)"
        )
        score_params.extend(score_patterns)
        score_params.extend(score_patterns)
    score_sql = "(" + " + ".join(score_parts) + ")" if score_parts else "0"

    price_join = ""
    filter_sql: list[str] = []
    filter_params: list[Any] = []
    if min_price is not None or max_price is not None:
        price_join = (
            f"LEFT JOIN `{_ident(postmeta)}` pm_price "
            "ON pm_price.post_id = p.ID AND pm_price.meta_key = '_price'"
        )
    if min_price is not None:
        filter_sql.append("AND CAST(pm_price.meta_value AS DECIMAL(12,2)) >= %s")
        filter_params.append(min_price)
    if max_price is not None:
        filter_sql.append("AND CAST(pm_price.meta_value AS DECIMAL(12,2)) <= %s")
        filter_params.append(max_price)
    if in_stock is True:
        filter_sql.append(
            f"AND EXISTS (SELECT 1 FROM `{_ident(postmeta)}` st "
            "WHERE st.post_id=p.ID AND st.meta_key='_stock_status' AND st.meta_value='instock')"
        )
    elif in_stock is False:
        filter_sql.append(
            f"AND EXISTS (SELECT 1 FROM `{_ident(postmeta)}` st "
            "WHERE st.post_id=p.ID AND st.meta_key='_stock_status' AND st.meta_value='outofstock')"
        )
    for rx in required_regexes[:4]:
        filter_sql.append("AND LOWER(p.post_title) REGEXP %s")
        filter_params.append(rx)

    where = f"""
        FROM `{posts_t}` p
        {price_join}
        WHERE p.post_type = 'product' AND p.post_status = 'publish'
          AND {match_sql}
          {' '.join(filter_sql)}
          {exclude_sql}
    """
    shared = list(match_params) + list(filter_params)
    count_sql = f"SELECT COUNT(DISTINCT p.ID) AS c {where}"
    page_sql = f"""
        SELECT p.ID AS id, {score_sql} AS relevance
        {where}
        ORDER BY relevance DESC, p.ID DESC
        LIMIT %s OFFSET %s
    """
    page_params = list(score_params) + shared + [int(limit), int(offset)]
    if count_sql.count("%s") != len(shared):
        raise RuntimeError("count SQL placeholder mismatch")
    if page_sql.count("%s") != len(page_params):
        raise RuntimeError("page SQL placeholder mismatch")
    return count_sql, shared, page_sql, page_params


def _terms_for(
    q: str,
    extra_keywords: Optional[list[str]],
    *,
    loose: bool,
) -> tuple[list[str], list[str], Optional[str], list[str]]:
    from weighted_search import (
        AMBIGUOUS_TOKENS,
        build_search_terms,
        fuzzy_variants,
        like_pattern,
        mysql_generation_regexp,
    )

    terms = build_search_terms(q, extra_keywords=extra_keywords)
    expanded = list(terms.get("expanded") or [])
    tokens = list(terms.get("tokens") or [])
    phrase = terms.get("phrase") or ""
    score_keywords = list(terms.get("score_keywords") or tokens or expanded)
    required = [
        mysql_generation_regexp(tok) for tok in list(terms.get("required_tokens") or [])[:4] if tok
    ]
    if loose and tokens:
        extra: list[str] = []
        for tok in tokens[:8]:
            if tok in AMBIGUOUS_TOKENS:
                continue
            extra.extend(fuzzy_variants(tok))
        expanded = list(dict.fromkeys(list(expanded) + extra))
    match = _patterns(expanded, limit=16)
    score = _patterns(score_keywords, limit=8)
    phrase_pat = like_pattern(phrase) if phrase else None
    if phrase_pat == "%":
        phrase_pat = None
    return match, score, phrase_pat, required


def _run(cur, repo, sql_bundle) -> tuple[int, list[int]]:
    count_sql, count_params, page_sql, page_params = sql_bundle
    log = getattr(repo, "_phase1_sql_log", None)
    cur.execute(count_sql, count_params)
    if isinstance(log, list):
        log.append(count_sql)
    total = int(cur.fetchone()["c"])
    cur.execute(page_sql, page_params)
    if isinstance(log, list):
        log.append(page_sql)
    ids = [int(row["id"]) for row in cur.fetchall()]
    return total, ids


def _remember_uuids(repo, cur, ids: list[int]) -> None:
    """Keep product-detail UUID lookup working. This is a page-sized upsert.

    Public ids are UUID5 values and cannot be reversed. Dropping the upsert
    makes `GET /products/{id}` 404 on a worker that has not seen the product.
    """
    pairs = [(str(uuid.uuid5(uuid.NAMESPACE_URL, f"samphone:{i}")), i) for i in ids]
    index = getattr(repo, "_uuid_index", None)
    if index is not None:
        for public_id, wc_id in pairs:
            index[public_id] = wc_id
    cur.executemany(
        """
        INSERT INTO samphone_id_map (product_uuid, wc_id)
        VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE wc_id=VALUES(wc_id)
        """,
        pairs,
    )


def run_title_sku_search(
    repo,
    *,
    q: str,
    extra_keywords: Optional[list[str]] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    in_stock: Optional[bool] = None,
    limit: int = 50,
    offset: int = 0,
    include_description: bool = False,
    fuzzy: bool = True,
) -> tuple[int, list[dict]]:
    match, score, phrase_pat, required = _terms_for(q, extra_keywords, loose=False)
    exact = exact_sku_code(q)
    if not match and not exact and not phrase_pat:
        return repo.search_page(
            q=None,
            min_price=min_price,
            max_price=max_price,
            in_stock=in_stock,
            sort="date_desc",
            limit=limit,
            offset=offset,
            include_description=include_description,
        )

    posts = repo._t("posts")
    postmeta = repo._t("postmeta")
    exclude_sql = repo._sql_exclude_orphan_variations("p")
    from weighted_search import build_search_terms

    tokens = list(build_search_terms(q, extra_keywords=extra_keywords).get("tokens") or [])
    token_patterns = _patterns(tokens, limit=8)

    def bundle(patterns: list[str], *, loose: bool, page_limit: int, page_offset: int):
        if loose:
            m, s, ph, req = _terms_for(q, extra_keywords, loose=True)
        else:
            m, s, ph, req = patterns, patterns[:8], phrase_pat, required
        return build_title_sku_sql(
            posts=posts,
            postmeta=postmeta,
            match_patterns=m,
            score_patterns=s,
            phrase_pattern=ph,
            required_regexes=req,
            min_price=min_price,
            max_price=max_price,
            in_stock=in_stock,
            exclude_sql=exclude_sql,
            limit=page_limit,
            offset=page_offset,
        )

    try:
        with repo.db.connect() as conn:
            with conn.cursor() as cur:
                sku_only: list[int] = []
                if exact:
                    sku_sql, sku_params = build_sku_lookup_sql(postmeta, exact)
                    log = getattr(repo, "_phase1_sql_log", None)
                    cur.execute(sku_sql, sku_params)
                    if isinstance(log, list):
                        log.append(sku_sql)
                    found = []
                    for row in cur.fetchall():
                        if row.get("id") is not None:
                            found.append(int(row["id"]))
                    if found:
                        title_checks = [phrase_pat] if phrase_pat else token_patterns[:4]
                        placeholders = ",".join(["%s"] * len(found))
                        not_title = " AND ".join(["p.post_title NOT LIKE %s"] * len(title_checks))
                        only_sql = (
                            f"SELECT p.ID AS id FROM `{_ident(posts)}` p "
                            f"WHERE p.ID IN ({placeholders}) AND p.post_type='product' "
                            f"AND p.post_status='publish' AND {not_title}"
                        )
                        cur.execute(only_sql, found + title_checks)
                        if isinstance(log, list):
                            log.append(only_sql)
                        sku_only = [int(row["id"]) for row in cur.fetchall() if row.get("id") is not None]

                head = sku_only[int(offset) : int(offset) + int(limit)] if sku_only else []
                title_offset = max(0, int(offset) - len(sku_only))
                title_limit = max(0, int(limit) - len(head))
                patterns = [phrase_pat] if phrase_pat else (token_patterns or match[:8])
                total, ids = (0, [])
                if title_limit > 0 and patterns:
                    total, ids = _run(
                        cur,
                        repo,
                        bundle(patterns, loose=False, page_limit=title_limit, page_offset=title_offset),
                    )
                    broader = [p for p in (token_patterns or match) if p not in patterns]
                    if total < int(limit) and broader:
                        total2, ids2 = _run(
                            cur,
                            repo,
                            bundle(broader, loose=False, page_limit=title_limit, page_offset=title_offset),
                        )
                        if total2 >= total:
                            total, ids = total2, ids2
                    if fuzzy and total < 3 and tokens:
                        try:
                            total2, ids2 = _run(
                                cur,
                                repo,
                                bundle(match, loose=True, page_limit=title_limit, page_offset=title_offset),
                            )
                            if total2 > total:
                                total, ids = total2, ids2
                        except Exception:
                            logger.debug("title fuzzy pass skipped", exc_info=True)
                elif patterns:
                    # Later pages still need the full title count.
                    count_only = bundle(patterns, loose=False, page_limit=1, page_offset=0)
                    count_sql, count_params, _page_sql, _page_params = count_only
                    cur.execute(count_sql, count_params)
                    total = int(cur.fetchone()["c"])
                seen = set(head)
                merged = list(head)
                for item_id in ids:
                    if item_id in seen or item_id in sku_only:
                        continue
                    seen.add(item_id)
                    merged.append(item_id)
                ids = merged[: int(limit)]
                total += len(sku_only)
            rows = repo._hydrate_products(conn, ids, include_description=include_description)
            if ids:
                try:
                    with conn.cursor() as cur:
                        _remember_uuids(repo, cur, ids)
                except Exception:
                    logger.debug("uuid map upsert skipped", exc_info=True)
    except Exception as exc:
        logger.warning("title/sku search failed, falling back to title LIKE: %s", exc)
        return repo.search_page(
            q=q,
            min_price=min_price,
            max_price=max_price,
            in_stock=in_stock,
            sort="date_desc",
            limit=limit,
            offset=offset,
            include_description=include_description,
        )

    by_id = {int(row.get("wc_id") or row.get("id")): row for row in rows}
    ordered = [by_id[i] for i in ids if i in by_id]
    return total, ordered if ordered else rows
