import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Check, ShoppingBag } from "lucide-react";
import { apiRequest, formatINR } from "@/services/api";
import type { Product } from "@/types";
import { useCart } from "@/hooks/useCart";
import { RecommendationStrip, type RecommendedProduct } from "@/components/RecommendationStrip";

const FALLBACK_IMG = "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=800&q=80";

export function ProductDetailPage() {
  const { slug } = useParams<{ slug: string }>();
  const { addToCart } = useCart();
  const [selectedVariantId, setSelectedVariantId] = useState<number | null>(null);
  const [qty, setQty] = useState(1);
  const [added, setAdded] = useState(false);

  const { data: product, isLoading } = useQuery<Product>({
    queryKey: ["product", slug],
    queryFn: () => apiRequest<Product>(`/catalog/products/${slug}`),
    enabled: Boolean(slug),
  });

  const { data: related } = useQuery<{ items: Product[] }>({
    queryKey: ["related", product?.category_slug],
    queryFn: () => apiRequest(`/catalog/products?category=${product?.category_slug}&page_size=4`),
    enabled: Boolean(product?.category_slug),
  });

  const { data: prodRecs } = useQuery<{
    similar_products: RecommendedProduct[];
    complete_the_look: RecommendedProduct[];
    customers_also_bought: RecommendedProduct[];
  }>({
    queryKey: ["recommendations-product", product?.id],
    queryFn: () => apiRequest(`/recommendations/product/${product?.id}`),
    enabled: Boolean(product?.id),
  });

  useEffect(() => {
    if (product?.id) {
      apiRequest("/customer/events", {
        method: "POST",
        body: JSON.stringify({ product_id: product.id, event_type: "view" }),
      }).catch(() => {});
    }
  }, [product?.id]);

  if (isLoading || !product) {
    return <div className="mx-auto max-w-7xl px-4 py-16 text-sm text-[#6B7280]">Loading product...</div>;
  }

  const activeVariant =
    product.variants.find((v) => v.id === selectedVariantId) ?? product.variants[0] ?? null;

  const handleAdd = async () => {
    await addToCart(product.id, activeVariant?.id ?? null, qty);
    setAdded(true);
    setTimeout(() => setAdded(false), 2000);
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <div className="text-xs text-[#6B7280] mb-6">
        <Link to="/" className="hover:text-[#6D5EF8]">Home</Link> /{" "}
        <Link to={`/shop?category=${product.category_slug}`} className="hover:text-[#6D5EF8]">
          {product.category_name}
        </Link>{" "}
        / <span className="text-[#171717]">{product.name}</span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-10">
        <div className="aspect-[4/5] overflow-hidden rounded-3xl border border-[#E5E7EB] bg-[#F7F7F5]">
          <img
            src={product.images[0]?.url || FALLBACK_IMG}
            alt={product.name}
            className="h-full w-full object-cover"
          />
        </div>

        <div className="flex flex-col">
          <span className="text-xs font-semibold uppercase tracking-wider text-[#6D5EF8]">
            {product.category_name} • {product.sku}
          </span>
          <h1 className="mt-2 font-display text-3xl font-bold text-[#171717]">{product.name}</h1>

          <div className="mt-4 flex items-baseline gap-3 tabular-nums">
            <span className="text-2xl font-bold text-[#171717]">{formatINR(product.price)}</span>
            {product.compare_at_price && (
              <span className="text-sm text-[#6B7280] line-through">{formatINR(product.compare_at_price)}</span>
            )}
            <span className="rounded-full bg-[#E6F7F5] px-2.5 py-0.5 text-xs font-semibold text-[#16A394]">
              {product.stock_quantity > 0 ? `${product.stock_quantity} units in stock` : "Out of Stock"}
            </span>
          </div>

          <p className="mt-5 text-sm text-[#6B7280] leading-relaxed">{product.description}</p>

          {product.variants.length > 0 && (
            <div className="mt-6">
              <div className="text-xs font-semibold uppercase tracking-wider text-[#6B7280] mb-2">Select Size</div>
              <div className="flex flex-wrap gap-2">
                {product.variants.map((v) => (
                  <button
                    key={v.id}
                    type="button"
                    onClick={() => setSelectedVariantId(v.id)}
                    className={`rounded-xl border px-4 py-2 text-xs font-semibold transition ${
                      (activeVariant?.id ?? null) === v.id
                        ? "border-[#6D5EF8] bg-[#EFEFFD] text-[#6D5EF8]"
                        : "border-[#E5E7EB] bg-white text-[#171717] hover:border-[#6D5EF8]"
                    }`}
                  >
                    {v.size}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="mt-6 flex items-center gap-4">
            <div className="inline-flex items-center rounded-xl border border-[#E5E7EB]">
              <button
                type="button"
                onClick={() => setQty((q) => Math.max(1, q - 1))}
                className="px-3 py-2 text-sm font-bold"
              >
                -
              </button>
              <span className="px-4 py-2 text-sm font-semibold tabular-nums">{qty}</span>
              <button
                type="button"
                onClick={() => setQty((q) => Math.min(product.stock_quantity, q + 1))}
                className="px-3 py-2 text-sm font-bold"
              >
                +
              </button>
            </div>

            <button
              type="button"
              disabled={product.stock_quantity <= 0}
              onClick={handleAdd}
              className="flex-1 inline-flex items-center justify-center gap-2 rounded-xl bg-[#6D5EF8] px-6 py-3 text-sm font-semibold text-white hover:bg-[#5B4AE6] disabled:opacity-50 transition"
            >
              {added ? <Check className="h-4 w-4" /> : <ShoppingBag className="h-4 w-4" />}
              {added ? "Added to Cart" : "Add to Cart"}
            </button>
          </div>

          <div className="mt-8 rounded-2xl border border-[#E5E7EB] bg-[#F7F7F5] p-4 text-xs text-[#6B7280] space-y-1.5">
            <div className="font-semibold text-[#171717]">Product Specifications</div>
            <p>{product.specifications}</p>
          </div>
        </div>
      </div>

      {/* AI Product Recommendations */}
      {prodRecs && (
        <div className="mt-12 divide-y divide-[#E5E7EB]">
          <RecommendationStrip title="Similar Products" items={prodRecs.similar_products} />
          <RecommendationStrip title="Complete the Look" items={prodRecs.complete_the_look} />
          <RecommendationStrip title="Customers Also Bought" items={prodRecs.customers_also_bought} />
        </div>
      )}

      {/* Related Products */}
      {(related?.items ?? []).filter((r) => r.id !== product.id).length > 0 && (
        <section className="mt-16">
          <h2 className="font-display text-xl font-bold mb-5">Related Products</h2>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-5">
            {(related?.items ?? [])
              .filter((r) => r.id !== product.id)
              .slice(0, 4)
              .map((rp) => (
                <Link
                  key={rp.id}
                  to={`/products/${rp.slug}`}
                  className="rounded-2xl border border-[#E5E7EB] bg-white p-3 hover:border-[#6D5EF8] transition"
                >
                  <div className="aspect-[4/5] overflow-hidden rounded-xl bg-[#F7F7F5]">
                    <img src={rp.images[0]?.url} alt={rp.name} className="h-full w-full object-cover" />
                  </div>
                  <div className="mt-2.5 font-display text-xs font-bold truncate">{rp.name}</div>
                  <div className="text-xs font-bold text-[#6D5EF8] tabular-nums">{formatINR(rp.price)}</div>
                </Link>
              ))}
          </div>
        </section>
      )}
    </div>
  );
}
