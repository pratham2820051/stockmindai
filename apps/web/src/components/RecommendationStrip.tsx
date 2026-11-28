import { Link } from "react-router-dom";
import { ShoppingBag, Sparkles } from "lucide-react";
import { formatINR } from "@/services/api";
import { useCart } from "@/hooks/useCart";

export interface RecommendedProduct {
  id: number;
  name: string;
  slug: string;
  sku: string;
  category_name: string;
  price: number;
  compare_at_price?: number | null;
  stock_quantity: number;
  image_url: string;
  default_variant_id?: number | null;
  reason: string;
}

export function RecommendationStrip({
  title,
  subtitle,
  items,
}: {
  title: string;
  subtitle?: string;
  items: RecommendedProduct[];
}) {
  const { addToCart } = useCart();

  if (!items || items.length === 0) return null;

  return (
    <section className="py-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="font-display text-xl font-bold flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#6D5EF8]" />
            {title}
          </h2>
          {subtitle && <p className="text-xs text-[#6B7280] mt-0.5">{subtitle}</p>}
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        {items.map((p) => (
          <div
            key={p.id}
            className="group flex flex-col rounded-2xl border border-[#E5E7EB] bg-white overflow-hidden shadow-xs hover:shadow-md transition"
          >
            <Link to={`/products/${p.slug}`} className="aspect-[4/5] overflow-hidden bg-[#F7F7F5] relative">
              <img
                src={p.image_url}
                alt={p.name}
                className="h-full w-full object-cover group-hover:scale-105 transition duration-300"
              />
              <span className="absolute top-2.5 left-2.5 rounded-full bg-white/95 px-2.5 py-0.5 text-[10px] font-semibold text-[#6D5EF8] shadow-xs">
                {p.reason}
              </span>
            </Link>
            <div className="flex flex-1 flex-col p-3.5">
              <span className="text-[11px] text-[#6B7280]">{p.category_name}</span>
              <Link to={`/products/${p.slug}`} className="mt-0.5 font-display text-sm font-bold hover:text-[#6D5EF8] line-clamp-1">
                {p.name}
              </Link>
              <div className="mt-1.5 flex items-baseline justify-between tabular-nums">
                <span className="text-sm font-bold text-[#171717]">{formatINR(p.price)}</span>
                <span className="text-[11px] text-[#16A394] font-medium">{p.stock_quantity} in stock</span>
              </div>
              <button
                type="button"
                onClick={() => addToCart(p.id, p.default_variant_id ?? null, 1)}
                className="mt-auto pt-3 w-full"
              >
                <span className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#171717] py-2 text-xs font-semibold text-white hover:bg-[#6D5EF8] transition">
                  <ShoppingBag className="h-3.5 w-3.5" /> Add to Cart
                </span>
              </button>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
