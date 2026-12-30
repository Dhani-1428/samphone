# Samphone SSH hardening report

**Date (UTC):** 2026-12-23  
**Mode:** READ-ONLY. No `sshd` changes. No user creation.

---

## Verdict

| Finding | Class |
|---|---|
| `PermitRootLogin yes` (effective) | RELEASE BLOCKER for “hardened admin access” |
| Password authentication **disabled** (effective) | VERIFIED LIVE |
| Pubkey authentication enabled | VERIFIED LIVE |
| No non-root sudo user / empty `sudo` group members | RELEASE BLOCKER path dependency |
| UFW allows 22/80/443 only | VERIFIED LIVE |
| Safe to flip `PermitRootLogin` today | **NO** — would lock out sole admin path | APPROVAL REQUIRED (multi-step) |

---

## Evidence

### Effective `sshd -T`

```text
port 22
permitrootlogin yes
pubkeyauthentication yes
passwordauthentication no
kbdinteractiveauthentication no
permitemptypasswords no
maxauthtries 6
x11forwarding yes
```

### Config sources

| File | Content |
|---|---|
| `/etc/ssh/sshd_config` L130 | `PermitRootLogin yes` |
| `sshd_config.d/00-local-hardening.conf` | `PasswordAuthentication no` |
| `sshd_config.d/60-cloudimg-settings.conf` | `PasswordAuthentication no` |
| `sshd_config.d/50-cloud-init.conf` | `PasswordAuthentication yes` (**overridden** by later/other drop-ins; effective = no) |

### Keys (fingerprints only)

`/root/.ssh/authorized_keys` (mode 600, 2 keys):

- `SHA256:65uE3YwoqsruUl7fSXBvuWGTfLm6GamtqZOoKjfulqA` (`samphone-vps-mac`, ED25519)
- `SHA256:f2b4R7GKqPYxwXEF2FGOCefWeI9bLgzlqGE72CYHddw` (`samphone-windows`, ED25519)

### Privilege model

- `getent group sudo` / `admin`: **no member users**
- No interactive UID ≥1000 human accounts observed
- `/etc/sudoers.d/90-cloud-init-users`: `root ALL=(ALL) NOPASSWD:ALL`
- Admin access today = **root + SSH key only**

### Firewall

UFW active: default deny inbound; allow 22/tcp, 80/tcp, 443/tcp (IPv4+IPv6).

---

## Goal state (after approved steps)

1. Dedicated sudo user (e.g. `samphoneadmin`) with key auth  
2. Proven second SSH session as that user + `sudo -n true`  
3. `PermitRootLogin no` (or `prohibit-password` only if still needed briefly — prefer `no`)  
4. Keep `PasswordAuthentication no`  
5. Resolve drop-in conflict: remove/override `50-cloud-init.conf` `PasswordAuthentication yes` so intent is unambiguous  
6. Optional later: `AllowUsers`, disable X11 forwarding  

---

## Safe remediation sequence (do not skip)

### Gate S1 — create alternate admin (no sshd lock yet)

```text
Authorize create sudo user samphoneadmin with SSH key (PermitRootLogin unchanged)
```

Steps (outline): create user, add to `sudo`, install **same or new** authorized key, `visudo`/`sudoers.d` NOPASSWD or passworded sudo as chosen, verify `ssh samphoneadmin@…` from a **second** client session while root session stays open.

### Gate S2 — prove access

```text
Authorize verify samphoneadmin SSH+sudo (read-only proof)
```

### Gate S3 — disable root login

```text
Authorize sshd PermitRootLogin no after samphoneadmin proven
```

| | |
|---|---|
| Backup | copy `/etc/ssh/sshd_config*` → `/root/security-rollback-20261223/sshd/` |
| Preflight | `sshd -t` |
| Apply | set `PermitRootLogin no`; reload `sshd` (not reboot) |
| Verify | root key login fails; sudo user works; existing root session remains until logout |
| Rollback | restore config from rollback dir; `sshd -t`; reload |

**Never** disable the current root session or remove root keys before S1–S2 pass.

---

## Classification summary

| Item | Class |
|---|---|
| Current key-only root SSH | ACCEPTED RISK short-term / RELEASE BLOCKER for launch hardening claim |
| Password auth off | VERIFIED LIVE |
| Hardening complete | APPROVAL REQUIRED (S1→S2→S3) |
