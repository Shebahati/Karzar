import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import NewCatalogManagerPage from "@/app/(dashboard)/customers/catalog-managers/new/page";
import CustomerDetailPage from "@/app/(dashboard)/customers/[id]/page";
import { validCatalogManagerCreate } from "@/services/catalog-managers";

const { create, setStatus, push, verifyPin, orderSection } = vi.hoisted(() => ({
  create: vi.fn(), setStatus: vi.fn(), push: vi.fn(), verifyPin: vi.fn(), orderSection: vi.fn(),
}));
const customer = { id: 21, phone: "09120000000", full_name: "Staff test", role: "catalog_manager", is_active: false,
  order_count: 7, created_at: "2026-01-01", category: null, tags: [], email: null, note: null };
const mockRouter = { push };
vi.mock("next/navigation", () => ({ useRouter: () => mockRouter, useParams: () => ({ id: "21" }) }));
vi.mock("@/config/env", () => ({ env: { USE_MOCK: false } }));
vi.mock("@/services/catalog", () => ({ catalogService: { verifyPin } }));
vi.mock("@/services/catalog-managers", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/catalog-managers")>();
  return { ...actual, catalogManagers: { create, setStatus } };
});
vi.mock("@/features/customers/queries", () => ({
  customersKeys: { all: ["customers"], detail: (id: number) => ["customers", "detail", id] },
  useCustomer: () => ({ data: customer, isPending: false }),
  useUpdateCustomer: () => ({ mutateAsync: vi.fn() }),
  useDeleteCustomer: () => ({ mutate: vi.fn() }),
}));
vi.mock("@/features/customers/components/customer-orders-section", () => ({
  CustomerOrdersSection: () => { orderSection(); return <p>Customer orders</p>; },
}));
vi.mock("@/components/step-up-dialog", () => ({ StepUpDialog: () => null }));

function mount(child: ReactNode) {
  const client = new QueryClient();
  return render(<QueryClientProvider client={client}>{child}</QueryClientProvider>);
}
afterEach(() => { cleanup(); create.mockReset(); setStatus.mockReset(); push.mockReset(); verifyPin.mockReset(); orderSection.mockReset(); });

async function approve() {
  const pin = await screen.findByLabelText("کد امنیتی (PIN)");
  fireEvent.change(pin, { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "تأیید و ادامه" }));
}

describe("catalog staff account UI", () => {
  it("does not create until PIN is verified and clears password inputs", async () => {
    verifyPin.mockResolvedValue({ secure_token: "one-time" });
    create.mockResolvedValue({ id: 21 });
    expect(validCatalogManagerCreate({ phone_number: customer.phone, full_name: "Staff test", password: "Example-password!" })).toBe(true);
    mount(<NewCatalogManagerPage />);
    fireEvent.change(screen.getByLabelText("نام و نام خانوادگی"), { target: { value: "Staff test" } });
    fireEvent.change(screen.getByLabelText("شماره موبایل"), { target: { value: customer.phone } });
    fireEvent.change(screen.getByLabelText("رمز عبور"), { target: { value: "Example-password!" } });
    fireEvent.change(screen.getByLabelText("تکرار رمز عبور"), { target: { value: "Example-password!" } });
    fireEvent.click(screen.getByRole("button", { name: "ساخت حساب غیرفعال" }));
    expect(create).not.toHaveBeenCalled();
    await approve();
    await waitFor(() => expect(create).toHaveBeenCalledWith({ phone_number: customer.phone, full_name: "Staff test", password: "Example-password!" }, "one-time"));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/customers/21"));
    expect((screen.getByLabelText("رمز عبور") as HTMLInputElement).value).toBe("");
  });

  it("uses only the staff controls on a staff account and revokes sessions after PIN", async () => {
    verifyPin.mockResolvedValue({ secure_token: "one-time" });
    setStatus.mockResolvedValue({ id: 21, is_active: false });
    mount(<CustomerDetailPage />);
    expect(screen.getByText("مدیریت حساب مدیر کاتالوگ")).toBeTruthy();
    expect(screen.queryByText("Customer orders")).toBeNull();
    expect(orderSection).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "حذف حساب مشتری" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "لغو نشست‌ها" }));
    expect(setStatus).not.toHaveBeenCalled();
    await approve();
    await waitFor(() => expect(setStatus).toHaveBeenCalledWith(21, false, "one-time"));
    expect(await screen.findByText("نشست‌های قبلی لغو شدند.")).toBeTruthy();
  });
});
