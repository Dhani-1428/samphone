import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { useLang } from "@/contexts/LanguageContext";
import type { AccountAddress } from "@/lib/account-store";
import { PHONE_COUNTRIES, shippingCountryName } from "@/lib/shipping-country";
import { cn } from "@/lib/utils";

const fieldInput = "border-black/[0.08] bg-[#F4F6F8] focus-visible:ring-brand/30";
const fieldLabel = "text-navy";

type Props = {
  address: AccountAddress;
  onChange: (next: AccountAddress) => void;
  showCompany?: boolean;
  showDeliveryCheckbox?: boolean;
  showIdentity?: boolean;
  fullName?: string;
  nif?: string;
  onIdentityChange?: (next: { fullName: string; nif: string }) => void;
};

export default function AccountAddressForm({
  address,
  onChange,
  showCompany = false,
  showDeliveryCheckbox = false,
  showIdentity = false,
  fullName = "",
  nif = "",
  onIdentityChange,
}: Props) {
  const { t } = useLang();
  const selected = shippingCountryName(address?.country);
  const countryNames = PHONE_COUNTRIES.map((c) => c.name as string);
  const options = countryNames.includes(selected) ? countryNames : [selected, ...countryNames];
  const safeAddress: AccountAddress = {
    street: address?.street ?? "",
    street2: address?.street2 ?? "",
    zip: address?.zip ?? "",
    city: address?.city ?? "",
    country: selected || "Portugal",
    phone: address?.phone ?? "",
    company: address?.company ?? "",
    useForDelivery: address?.useForDelivery !== false,
  };
  const set = (patch: Partial<AccountAddress>) => onChange({ ...safeAddress, ...patch });

  return (
    <div className="space-y-4">
      {showIdentity ? (
        <>
          <div className="space-y-2">
            <Label htmlFor="acc-fullname" className={fieldLabel}>
              {t("checkout_full_name")}
            </Label>
            <Input
              id="acc-fullname"
              autoComplete="name"
              className={fieldInput}
              value={fullName}
              onChange={(e) => onIdentityChange?.({ fullName: e.target.value, nif })}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="acc-nif" className={fieldLabel}>
              {t("reg_nif")}
            </Label>
            <Input
              id="acc-nif"
              className={fieldInput}
              value={nif}
              placeholder={t("reg_nif_placeholder")}
              onChange={(e) => onIdentityChange?.({ fullName, nif: e.target.value })}
            />
          </div>
        </>
      ) : null}

      {showCompany ? (
        <div className="space-y-2">
          <Label htmlFor="acc-company" className={fieldLabel}>
            {t("account_field_company")}
          </Label>
          <Input
            id="acc-company"
            className={fieldInput}
            value={safeAddress.company}
            onChange={(e) => set({ company: e.target.value })}
          />
        </div>
      ) : null}

      <div className="space-y-2">
        <Label htmlFor="acc-street" className={fieldLabel}>
          {t("account_field_street")}
        </Label>
        <Input
          id="acc-street"
          className={fieldInput}
          value={safeAddress.street}
          onChange={(e) => set({ street: e.target.value })}
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor="acc-street2" className={fieldLabel}>
          {t("account_field_street2")}
        </Label>
        <Input
          id="acc-street2"
          className={fieldInput}
          value={safeAddress.street2}
          onChange={(e) => set({ street2: e.target.value })}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="acc-zip" className={fieldLabel}>
            {t("account_field_zip")}
          </Label>
          <Input id="acc-zip" className={fieldInput} value={safeAddress.zip} onChange={(e) => set({ zip: e.target.value })} />
        </div>
        <div className="space-y-2">
          <Label htmlFor="acc-city" className={fieldLabel}>
            {t("account_field_city")}
          </Label>
          <Input id="acc-city" className={fieldInput} value={safeAddress.city} onChange={(e) => set({ city: e.target.value })} />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="acc-country" className={fieldLabel}>
            {t("account_field_country")}
          </Label>
          <select
            id="acc-country"
            value={selected}
            onChange={(e) => set({ country: e.target.value })}
            className={cn(
              "flex h-10 w-full rounded-md border border-black/[0.08] bg-[#F4F6F8] px-3 py-2 text-sm text-navy ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/30",
            )}
          >
            {options.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-2">
          <Label htmlFor="acc-phone" className={fieldLabel}>
            {t("account_field_phone")}
          </Label>
          <Input
            id="acc-phone"
            type="tel"
            className={fieldInput}
            placeholder="01 45 96 32 25"
            value={safeAddress.phone}
            onChange={(e) => set({ phone: e.target.value })}
          />
        </div>
      </div>

      {showDeliveryCheckbox ? (
        <label className="flex items-center gap-2 text-sm text-foreground cursor-pointer">
          <Checkbox
            checked={safeAddress.useForDelivery}
            onCheckedChange={(v) => set({ useForDelivery: v === true })}
          />
          {t("account_use_delivery_address")}
        </label>
      ) : null}
    </div>
  );
}
