import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Trash2, ArrowRight, ShoppingBag } from "lucide-react";
import { useCart } from "@/hooks/useCart";
import { apiRequest, formatINR } from "@/services/api";
import { RecommendationStrip, type RecommendedProduct } from "@/components/RecommendationStrip";

export function CartPage() {
  const { cart, isLoading, updateQuantity, removeItem } = useCart();
  const { data: cartRecs } = useQuery<{
    suggested_addons: RecommendedProduct[];
    frequently_bought_together: RecommendedProduct[];
  }>({
    queryKey: ["recommendations-cart", cart?.item_count],
    queryFn: () => apiRequest("/recommendations/cart"),
  });

  if (isLoading) {
    return <div className="mx-auto max-w-5xl px-4 py-12 text-sm text-[#6B7280]">Loading your cart...</div>;
  }

  const items = cart?.items ?? [];

  if (items.length === 0) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-20 text-center">
        <ShoppingBag className="mx-auto h-12 w-12 text-[#6B7280]" />
        <h1 className="mt-4 font-display text-2xl font-bold">Your cart is empty</h1>
        <p className="mt-2 text-sm text-[#6B7280]">Explore our Indian D2C fashion collection to add items.</p>
        <Link
          to="/shop"
          className="mt-6 inline-flex items-center gap-2 rounded-full bg-[#6D5EF8] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[#5B4AE6] transition"
        >
          Browse Catalog <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    );
  }

  const subtotal = Number(cart?.subtotal ?? 0);
  const shipping = subtotal >= 999 ? 0 : 79;

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <h1 className="font-display text-3xl font-bold mb-8">Shopping Cart</h1>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-4">
          {items.map((item) => (
            <div
              key={item.id}
              className="flex gap-4 rounded-2xl border border-[#E5E7EB] bg-white p-4 items-center"
            >
              <img
                src={item.image_url}
                alt={item.product_name}
                className="h-24 w-20 rounded-xl object-cover bg-[#F7F7F5]"
              />
              <div className="flex-1 min-w-0">
                <Link to={`/products/${item.product_slug}`} className="font-display text-sm font-bold hover:text-[#6D5EF8]">
                  {item.product_name}
                </Link>
                <div className="text-xs text-[#6B7280] mt-0.5">
                  SKU: {item.sku} • Size: {item.size}
                </div>
                <div className="mt-2 text-sm font-bold tabular-nums">{formatINR(item.unit_price)}</div>
              </div>

              <div className="flex items-center gap-3">
                <div className="inline-flex items-center rounded-xl border border-[#E5E7EB]">
                  <button
                    type="button"
                    onClick={() => updateQuantity(item.id, item.quantity - 1)}
                    className="px-2.5 py-1 text-sm font-bold"
                  >
                    -
                  </button>
                  <span className="px-3 py-1 text-xs font-semibold tabular-nums">{item.quantity}</span>
                  <button
                    type="button"
                    disabled={item.quantity >= item.available_stock}
                    onClick={() => updateQuantity(item.id, item.quantity + 1)}
                    className="px-2.5 py-1 text-sm font-bold disabled:opacity-40"
                  >
                    +
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => removeItem(item.id)}
                  className="p-2 text-[#6B7280] hover:text-[#DC2626] transition"
                  title="Remove item"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>

        <div className="rounded-2xl border border-[#E5E7EB] bg-[#F7F7F5] p-6 h-fit">
          <h2 className="font-display text-lg font-bold">Order Summary</h2>
          <div className="mt-4 space-y-2 text-sm tabular-nums">
            <div className="flex justify-between">
              <span className="text-[#6B7280]">Subtotal</span>
              <span className="font-semibold">{formatINR(subtotal)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#6B7280]">Shipping</span>
              <span className="font-semibold">{shipping === 0 ? "Free" : formatINR(shipping)}</span>
            </div>
            <div className="border-t border-[#E5E7EB] pt-3 flex justify-between text-base font-bold">
              <span>Total</span>
              <span className="text-[#6D5EF8]">{formatINR(subtotal + shipping)}</span>
            </div>
          </div>

          <Link
            to="/checkout"
            className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-[#6D5EF8] py-3 text-sm font-semibold text-white hover:bg-[#5B4AE6] transition"
          >
            Proceed to Checkout <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </div>

      {cartRecs && (
        <div className="mt-12 divide-y divide-[#E5E7EB]">
          <RecommendationStrip title="Frequently Bought Together" items={cartRecs.frequently_bought_together} />
          <RecommendationStrip title="Suggested Add-ons" items={cartRecs.suggested_addons} />
        </div>
      )}
    </div>
  );
}
