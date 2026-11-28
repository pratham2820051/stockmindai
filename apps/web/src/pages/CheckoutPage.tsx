import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { useCart } from "@/hooks/useCart";
import { apiRequest, formatINR } from "@/services/api";
import type { Order } from "@/types";

const checkoutSchema = z.object({
  customer_name: z.string().min(2, "Name is required"),
  customer_email: z.string().email("Valid email required"),
  customer_phone: z.string().min(8, "Valid phone required"),
  shipping_address: z.string().min(8, "Complete shipping address required"),
  payment_method: z.enum(["demo_cod", "demo_upi"]),
});

type CheckoutForm = z.infer<typeof checkoutSchema>;

export function CheckoutPage() {
  const { user } = useAuth();
  const { cart, refreshCart } = useCart();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<CheckoutForm>({
    resolver: zodResolver(checkoutSchema),
    defaultValues: {
      customer_name: user?.full_name || "",
      customer_email: user?.email || "",
      customer_phone: user?.phone || "",
      shipping_address: "100 Feet Road, Indiranagar, Bengaluru, Karnataka 560038",
      payment_method: "demo_cod",
    },
  });

  useEffect(() => {
    if (user) {
      reset((prev) => ({
        ...prev,
        customer_name: prev.customer_name || user.full_name || "",
        customer_email: prev.customer_email || user.email || "",
        customer_phone: prev.customer_phone || user.phone || "",
      }));
    }
  }, [user, reset]);

  const onSubmit = async (data: CheckoutForm) => {
    setError(null);
    setSubmitting(true);
    try {
      const idempotency_key = `web-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      const order = await apiRequest<Order>("/orders/checkout", {
        method: "POST",
        body: JSON.stringify({ ...data, idempotency_key }),
      });
      refreshCart();
      navigate(`/order-confirmation/${order.id}`);
    } catch (err: any) {
      setError(err.message || "Checkout failed");
    } finally {
      setSubmitting(false);
    }
  };

  const subtotal = Number(cart?.subtotal ?? 0);
  const shipping = subtotal >= 999 ? 0 : 79;

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <h1 className="font-display text-3xl font-bold mb-2">Demo Checkout</h1>
      <p className="text-xs text-[#6B7280] mb-8">
        Transactional PostgreSQL checkout with atomic stock deduction. No real payment card data is collected.
      </p>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <form onSubmit={handleSubmit(onSubmit)} className="lg:col-span-2 space-y-5 rounded-2xl border border-[#E5E7EB] bg-white p-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold mb-1">Full Name</label>
              <input
                {...register("customer_name")}
                className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2 text-sm outline-none focus:border-[#6D5EF8]"
              />
              {errors.customer_name && <p className="text-xs text-[#DC2626] mt-1">{errors.customer_name.message}</p>}
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Email</label>
              <input
                {...register("customer_email")}
                className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2 text-sm outline-none focus:border-[#6D5EF8]"
              />
              {errors.customer_email && <p className="text-xs text-[#DC2626] mt-1">{errors.customer_email.message}</p>}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1">Phone Number</label>
            <input
              {...register("customer_phone")}
              className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2 text-sm outline-none focus:border-[#6D5EF8]"
            />
            {errors.customer_phone && <p className="text-xs text-[#DC2626] mt-1">{errors.customer_phone.message}</p>}
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1">Shipping Address</label>
            <textarea
              rows={3}
              {...register("shipping_address")}
              className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2 text-sm outline-none focus:border-[#6D5EF8]"
            />
            {errors.shipping_address && <p className="text-xs text-[#DC2626] mt-1">{errors.shipping_address.message}</p>}
          </div>

          <div>
            <label className="block text-xs font-semibold mb-2">Demo Payment Method</label>
            <div className="grid grid-cols-2 gap-3">
              <label className="flex items-center gap-2 rounded-xl border border-[#E5E7EB] p-3 text-xs font-medium cursor-pointer">
                <input type="radio" value="demo_cod" {...register("payment_method")} />
                Demo Cash on Delivery
              </label>
              <label className="flex items-center gap-2 rounded-xl border border-[#E5E7EB] p-3 text-xs font-medium cursor-pointer">
                <input type="radio" value="demo_upi" {...register("payment_method")} />
                Mock UPI Instant Pay
              </label>
            </div>
          </div>

          {error && <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-[#DC2626]">{error}</div>}

          <button
            type="submit"
            disabled={submitting || (cart?.items.length ?? 0) === 0}
            className="w-full rounded-xl bg-[#6D5EF8] py-3 text-sm font-semibold text-white hover:bg-[#5B4AE6] disabled:opacity-50 transition"
          >
            {submitting ? "Processing Atomic Order..." : "Place Demo Order"}
          </button>
        </form>

        <div className="rounded-2xl border border-[#E5E7EB] bg-[#F7F7F5] p-6 h-fit space-y-4">
          <h2 className="font-display text-base font-bold">Items ({cart?.item_count ?? 0})</h2>
          <div className="space-y-2 text-xs">
            {(cart?.items ?? []).map((it) => (
              <div key={it.id} className="flex justify-between gap-2">
                <span className="truncate">{it.product_name} × {it.quantity}</span>
                <span className="font-semibold tabular-nums">{formatINR(it.line_total)}</span>
              </div>
            ))}
          </div>
          <div className="border-t border-[#E5E7EB] pt-3 space-y-1.5 text-sm tabular-nums">
            <div className="flex justify-between text-xs text-[#6B7280]">
              <span>Shipping</span>
              <span>{shipping === 0 ? "Free" : formatINR(shipping)}</span>
            </div>
            <div className="flex justify-between font-bold text-base">
              <span>Payable</span>
              <span className="text-[#6D5EF8]">{formatINR(subtotal + shipping)}</span>
            </div>
          </div>
          <div className="flex items-center gap-2 text-[11px] text-[#16A394]">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            Protected against duplicate submissions & overselling
          </div>
        </div>
      </div>
    </div>
  );
}
