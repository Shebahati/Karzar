import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProductBrandSelect } from "@/features/catalog/components/product-brand-select";

afterEach(cleanup);

describe("product brand selection on edit", () => {
  const insize = { id: 3, name: "INSIZE | اینسایز" };
  const dasqua = { id: 4, name: "Dasqua" };

  it("displays persisted INSIZE before and after the list loads without a change", () => {
    const onChange = vi.fn();
    const { rerender } = render(<ProductBrandSelect value="3" onChange={onChange} brands={[]} currentBrand={insize} loading />);
    const select = screen.getByRole("combobox") as HTMLSelectElement;
    expect(select.value).toBe("3");
    expect(select.selectedOptions[0].textContent).toBe(insize.name);
    rerender(<ProductBrandSelect value="3" onChange={onChange} brands={[dasqua, insize]} currentBrand={insize} loading={false} />);
    expect(select.value).toBe("3");
    expect(select.selectedOptions[0].textContent).toBe(insize.name);
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.change(select, { target: { value: "4" } });
    expect(onChange).toHaveBeenCalledWith("4");
  });

  it("handles product hydration after the brand list and preserves a truly unassigned brand", () => {
    const onChange = vi.fn();
    const { rerender } = render(<ProductBrandSelect value="" onChange={onChange} brands={[insize, dasqua]} loading={false} />);
    const select = screen.getByRole("combobox") as HTMLSelectElement;
    expect(select.value).toBe("");
    rerender(<ProductBrandSelect value="4" onChange={onChange} brands={[insize, dasqua]} currentBrand={dasqua} loading={false} />);
    expect(select.value).toBe("4");
    expect(onChange).not.toHaveBeenCalled();
  });
});
