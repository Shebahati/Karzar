"use client";

type BrandOption = { id: number; name: string };

export function ProductBrandSelect({
  value, onChange, brands, currentBrand, loading,
}: {
  value: string;
  onChange: (value: string) => void;
  brands: BrandOption[];
  currentBrand?: BrandOption | null;
  loading: boolean;
}) {
  // Keep the persisted option available even before the independent list request resolves.
  const options = [...brands];
  if (currentBrand && !options.some((brand) => brand.id === currentBrand.id)) {
    options.push(currentBrand);
  }
  return (
    <select
      aria-label="برند"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      disabled={loading}
      className="flex h-11 w-full rounded-lg bg-input px-4 py-2 text-sm text-foreground shadow-soft disabled:opacity-50"
    >
      <option value="" disabled>انتخاب برند</option>
      {value && !options.some((brand) => String(brand.id) === value) && (
        <option value={value}>برند #{value}</option>
      )}
      {options.map((brand) => (
        <option key={brand.id} value={String(brand.id)}>{brand.name}</option>
      ))}
    </select>
  );
}
