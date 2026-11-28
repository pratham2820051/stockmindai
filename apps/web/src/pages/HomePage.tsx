import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, ShieldCheck, Sparkles, TrendingUp } from "lucide-react";
import { apiRequest, formatINR } from "@/services/api";
import type { Category, Product } from "@/types";
import { useCart } from "@/hooks/useCart";
import { RecommendationStrip, type RecommendedProduct } from "@/components/RecommendationStrip";

const FALLBACK_IMG = "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=800&q=80";

export function HomePage() {
  const { addToCart } = useCart();

  const { data: categories = [] } = useQuery<Category[]>({
    queryKey: ["categories"],
    queryFn: () => apiRequest<Category[]>("/catalog/categories"),
  });

  const { data: featured } = useQuery<{ items: Product[] }>({
    queryKey: ["products", "featured"],
    queryFn: () => apiRequest<{ items: Product[] }>("/catalog/products?featured=true&page_size=8"),
  });

  const { data: newest } = useQuery<{ items: Product[] }>({
    queryKey: ["products", "newest"],
    queryFn: () => apiRequest<{ items: Product[] }>("/catalog/products?sort=newest&page_size=4"),
  });

  const { data: homeRecs } = useQuery<{
    recommended_for_you: RecommendedProduct[];
    trending: RecommendedProduct[];
    popular_in_category: RecommendedProduct[];
    recently_viewed: RecommendedProduct[];
    frequently_bought_together: RecommendedProduct[];
  }>({
    queryKey: ["recommendations-home"],
    queryFn: () => apiRequest("/recommendations/home"),
  });

  const heroItems = featured?.items ?? [];
  const leftColItems = heroItems.filter((_, idx) => idx % 2 === 0);
  const rightColItems = heroItems.filter((_, idx) => idx % 2 === 1);
  const col1 = leftColItems.length > 0 ? leftColItems : heroItems;
  const col2 = rightColItems.length > 0 ? rightColItems : heroItems;

  return (
    <div>
      {/* Hero Banner */}
      <section className="relative overflow-hidden bg-gradient-to-br from-[#F5F3FF] via-white to-[#E6F7F5] border-b border-[#E5E7EB]">
        <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:py-12 grid grid-cols-1 lg:grid-cols-2 gap-10 lg:gap-12 items-center">
          <div className="flex flex-col items-center text-center lg:items-start lg:text-left">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#EFEFFD] px-3 py-1 text-xs font-semibold text-[#6D5EF8]">
              <Sparkles className="h-3.5 w-3.5" />
              Handcrafted Indian D2C Fashion & Lifestyle
            </span>
            <h1 className="mt-4 font-display text-4xl sm:text-5xl font-extrabold tracking-tight text-[#171717] leading-[1.1]">
              Thoughtful Styles. <span className="text-[#6D5EF8]">Zero-Waste Inventory.</span>
            </h1>
            <p className="mt-4 text-base text-[#6B7280] max-w-xl leading-relaxed">
              Shop curated Indian handloom kurtas, linen shirts, sarees, and footwear—backed by StockMind AI's return-aware demand intelligence.
            </p>
            <div className="mt-7 flex flex-wrap justify-center lg:justify-start gap-3">
              <Link
                to="/shop"
                className="inline-flex items-center gap-2 rounded-full bg-[#6D5EF8] px-6 py-3 text-sm font-semibold text-white shadow-sm hover:bg-[#5B4AE6] transition"
              >
                Shop Collection <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/seller"
                className="inline-flex items-center gap-2 rounded-full border border-[#E5E7EB] bg-white px-6 py-3 text-sm font-semibold text-[#171717] hover:border-[#6D5EF8] hover:text-[#6D5EF8] transition"
              >
                Explore Seller OS
              </Link>
            </div>
            <div className="mt-7 flex flex-wrap justify-center lg:justify-start gap-6 text-xs text-[#6B7280]">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-[#16A394]" /> Real-time Stock Sync
              </span>
              <span className="inline-flex items-center gap-1.5">
                <TrendingUp className="h-4 w-4 text-[#6D5EF8]" /> 7-Day ML Forecasting
              </span>
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="h-4 w-4 text-[#16A394]" /> Easy Demo Checkout
              </span>
            </div>
          </div>

          <div className="relative h-[420px] sm:h-[460px] lg:h-[500px] overflow-hidden">
            <div className="pointer-events-none absolute inset-x-0 top-0 z-10 h-10 bg-gradient-to-b from-[#F5F3FF]/90 via-[#F5F3FF]/40 to-transparent" />
            <div className="pointer-events-none absolute inset-x-0 bottom-0 z-10 h-10 bg-gradient-to-t from-[#EFF9F8]/95 via-[#EFF9F8]/40 to-transparent" />
            <div className="grid grid-cols-2 gap-4 h-full">
              <div className="hero-marquee-col overflow-hidden h-full">
                <div className="hero-marquee-up flex flex-col">
                  {[...col1, ...col1].map((p, idx) => (
                    <div key={`col1-${p.id}-${idx}`} className="pb-4 shrink-0">
                      <Link
                        to={`/products/${p.slug}`}
                        className="block group rounded-2xl border border-[#E5E7EB] bg-white p-2.5 shadow-xs hover:shadow-md transition"
                      >
                        <div className="aspect-[4/5] overflow-hidden rounded-xl bg-[#F7F7F5]">
                          <img
                            src={p.images[0]?.url || FALLBACK_IMG}
                            alt={p.name}
                            className="h-full w-full object-cover group-hover:scale-105 transition duration-300"
                          />
                        </div>
                        <div className="mt-2.5 px-1">
                          <div className="text-xs font-semibold truncate">{p.name}</div>
                          <div className="text-xs font-bold text-[#6D5EF8] tabular-nums mt-0.5">{formatINR(p.price)}</div>
                        </div>
                      </Link>
                    </div>
                  ))}
                </div>
              </div>

              <div className="hero-marquee-col overflow-hidden h-full">
                <div className="hero-marquee-down flex flex-col">
                  {[...col2, ...col2].map((p, idx) => (
                    <div key={`col2-${p.id}-${idx}`} className="pb-4 shrink-0">
                      <Link
                        to={`/products/${p.slug}`}
                        className="block group rounded-2xl border border-[#E5E7EB] bg-white p-2.5 shadow-xs hover:shadow-md transition"
                      >
                        <div className="aspect-[4/5] overflow-hidden rounded-xl bg-[#F7F7F5]">
                          <img
                            src={p.images[0]?.url || FALLBACK_IMG}
                            alt={p.name}
                            className="h-full w-full object-cover group-hover:scale-105 transition duration-300"
                          />
                        </div>
                        <div className="mt-2.5 px-1">
                          <div className="text-xs font-semibold truncate">{p.name}</div>
                          <div className="text-xs font-bold text-[#6D5EF8] tabular-nums mt-0.5">{formatINR(p.price)}</div>
                        </div>
                      </Link>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Categories */}
      <section className="mx-auto max-w-7xl px-4 py-12 sm:px-6">
        <div className="flex items-center justify-between mb-6">
          <h2 className="font-display text-2xl font-bold">Shop by Category</h2>
          <Link to="/shop" className="text-xs font-semibold text-[#6D5EF8] hover:underline">
            View all →
          </Link>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
          {categories.map((c) => (
            <Link
              key={c.id}
              to={`/shop?category=${c.slug}`}
              className="rounded-2xl border border-[#E5E7EB] bg-[#F7F7F5] p-4 hover:border-[#6D5EF8] hover:bg-[#EFEFFD]/50 transition"
            >
              <div className="font-display text-sm font-bold text-[#171717]">{c.name}</div>
              <p className="mt-1 text-xs text-[#6B7280] line-clamp-2">{c.description}</p>
            </Link>
          ))}
        </div>
      </section>

      {/* Best-Selling / Featured Products */}
      <section className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h2 className="font-display text-2xl font-bold">Featured & Best-Selling</h2>
            <p className="text-xs text-[#6B7280] mt-1">Live inventory directly from PostgreSQL</p>
          </div>
          <Link to="/shop" className="text-xs font-semibold text-[#6D5EF8] hover:underline">
            Explore Catalog →
          </Link>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {(featured?.items ?? []).map((p) => (
            <div
              key={p.id}
              className="group flex flex-col rounded-2xl border border-[#E5E7EB] bg-white overflow-hidden shadow-xs hover:shadow-md transition"
            >
              <Link to={`/products/${p.slug}`} className="aspect-[3/4] overflow-hidden bg-[#F7F7F5] relative">
                <img
                  src={p.images[0]?.url}
                  alt={p.name}
                  className="h-full w-full object-cover group-hover:scale-105 transition duration-300"
                />
                {p.stock_quantity <= p.reorder_point && p.stock_quantity > 0 && (
                  <span className="absolute top-3 left-3 rounded-full bg-amber-100 px-2.5 py-0.5 text-[10px] font-semibold text-[#D97706]">
                    Only {p.stock_quantity} left
                  </span>
                )}
              </Link>
              <div className="flex flex-1 flex-col p-4">
                <span className="text-[11px] font-medium text-[#6B7280]">{p.category_name}</span>
                <Link to={`/products/${p.slug}`} className="mt-1 font-display text-sm font-bold hover:text-[#6D5EF8]">
                  {p.name}
                </Link>
                <div className="mt-2 flex items-baseline gap-2 tabular-nums">
                  <span className="text-base font-bold text-[#171717]">{formatINR(p.price)}</span>
                  {p.compare_at_price && (
                    <span className="text-xs text-[#6B7280] line-through">{formatINR(p.compare_at_price)}</span>
                  )}
                </div>
                <button
                  type="button"
                  disabled={p.stock_quantity <= 0}
                  onClick={() => addToCart(p.id, p.variants[0]?.id ?? null, 1)}
                  className="mt-auto pt-3 w-full"
                >
                  <span className="block w-full rounded-xl bg-[#171717] py-2 text-xs font-semibold text-white hover:bg-[#6D5EF8] transition">
                    {p.stock_quantity > 0 ? "Add to Cart" : "Out of Stock"}
                  </span>
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* AI Recommendations Sections */}
      {homeRecs && (
        <div className="mx-auto max-w-7xl px-4 sm:px-6 divide-y divide-[#E5E7EB]">
          <RecommendationStrip
            title="Recommended for You"
            subtitle="Hybrid AI ranking using your activity, category affinity & live stock"
            items={homeRecs.recommended_for_you}
          />
          <RecommendationStrip
            title="Trending Products"
            subtitle="Most purchased styles across the store"
            items={homeRecs.trending}
          />
          <RecommendationStrip
            title="Popular in Your Category"
            items={homeRecs.popular_in_category}
          />
          <RecommendationStrip
            title="Recently Viewed"
            items={homeRecs.recently_viewed}
          />
          <RecommendationStrip
            title="Frequently Bought Together"
            items={homeRecs.frequently_bought_together}
          />
        </div>
      )}

      {/* New Arrivals */}
      <section className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
        <h2 className="font-display text-2xl font-bold mb-6">New Arrivals</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {(newest?.items ?? []).map((p) => (
            <Link
              key={p.id}
              to={`/products/${p.slug}`}
              className="rounded-2xl border border-[#E5E7EB] bg-[#F7F7F5] p-3 hover:border-[#6D5EF8] transition"
            >
              <div className="aspect-[4/3] overflow-hidden rounded-xl bg-white">
                <img src={p.images[0]?.url || FALLBACK_IMG} alt={p.name} className="h-full w-full object-cover" />
              </div>
              <div className="mt-3 font-display text-sm font-semibold truncate">{p.name}</div>
              <div className="text-xs font-bold text-[#6D5EF8] tabular-nums mt-0.5">{formatINR(p.price)}</div>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
