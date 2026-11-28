import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { apiRequest, formatINR } from "@/services/api";
import type { Category, Product } from "@/types";
import { useCart } from "@/hooks/useCart";

const FALLBACK_IMG = "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=800&q=80";

export function ShopPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { addToCart } = useCart();

  const search = searchParams.get("search") || "";
  const category = searchParams.get("category") || "";
  const sort = searchParams.get("sort") || "popular";
  const page = Number(searchParams.get("page") || "1");
  const [maxPrice, setMaxPrice] = useState<string>(searchParams.get("max_price") || "");

  const { data: categories = [] } = useQuery<Category[]>({
    queryKey: ["categories"],
    queryFn: () => apiRequest<Category[]>("/catalog/categories"),
  });

  const queryStr = new URLSearchParams({
    ...(search ? { search } : {}),
    ...(category ? { category } : {}),
    ...(maxPrice ? { max_price: maxPrice } : {}),
    sort,
    page: String(page),
    page_size: "12",
  }).toString();

  const { data, isLoading } = useQuery<{ items: Product[]; total: number; page: number; page_size: number }>({
    queryKey: ["products", queryStr],
    queryFn: () => apiRequest(`/catalog/products?${queryStr}`),
  });

  const updateParam = (key: string, val: string) => {
    const next = new URLSearchParams(searchParams);
    if (val) next.set(key, val);
    else next.delete(key);
    if (key !== "page") next.set("page", "1");
    setSearchParams(next);
  };

  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / 12));

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-[#E5E7EB] pb-6">
        <div>
          <h1 className="font-display text-3xl font-bold">Catalog</h1>
          <p className="text-xs text-[#6B7280] mt-1">
            Showing {data?.items.length ?? 0} of {data?.total ?? 0} products
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#6B7280]" />
            <input
              type="text"
              value={search}
              onChange={(e) => updateParam("search", e.target.value)}
              placeholder="Filter by name or SKU..."
              className="rounded-full border border-[#E5E7EB] bg-[#F7F7F5] py-1.5 pl-8 pr-3 text-xs outline-none focus:border-[#6D5EF8] focus:bg-white"
            />
          </div>

          <select
            value={category}
            onChange={(e) => updateParam("category", e.target.value)}
            className="rounded-full border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs outline-none"
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.id} value={c.slug}>{c.name}</option>
            ))}
          </select>

          <select
            value={maxPrice}
            onChange={(e) => {
              setMaxPrice(e.target.value);
              updateParam("max_price", e.target.value);
            }}
            className="rounded-full border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs outline-none"
          >
            <option value="">Any Price</option>
            <option value="1500">Under ₹1,500</option>
            <option value="2500">Under ₹2,500</option>
            <option value="3500">Under ₹3,500</option>
          </select>

          <select
            value={sort}
            onChange={(e) => updateParam("sort", e.target.value)}
            className="rounded-full border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs outline-none"
          >
            <option value="popular">Sort: Popular</option>
            <option value="price_asc">Price: Low to High</option>
            <option value="price_desc">Price: High to Low</option>
            <option value="newest">Newest</option>
          </select>
        </div>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 mt-8">
          {[...Array(8)].map((_, i) => (
            <div key={i} className="h-80 rounded-2xl bg-[#F7F7F5] animate-pulse" />
          ))}
        </div>
      ) : (data?.items.length ?? 0) === 0 ? (
        <div className="py-20 text-center text-sm text-[#6B7280]">
          No products match your filters.{" "}
          <button type="button" onClick={() => setSearchParams({})} className="text-[#6D5EF8] font-semibold underline">
            Reset filters
          </button>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 mt-8">
            {data?.items.map((p) => (
              <div
                key={p.id}
                className="group flex flex-col rounded-2xl border border-[#E5E7EB] bg-white overflow-hidden shadow-xs hover:shadow-md transition"
              >
                <Link to={`/products/${p.slug}`} className="aspect-[3/4] overflow-hidden bg-[#F7F7F5] relative">
                  <img
                    src={p.images[0]?.url || FALLBACK_IMG}
                    alt={p.name}
                    className="h-full w-full object-cover group-hover:scale-105 transition duration-300"
                  />
                  <span className="absolute bottom-2.5 left-2.5 rounded-full bg-white/90 px-2.5 py-0.5 text-[10px] font-medium text-[#171717]">
                    {p.stock_quantity > 0 ? `${p.stock_quantity} in stock` : "Out of stock"}
                  </span>
                </Link>
                <div className="flex flex-1 flex-col p-4">
                  <span className="text-[11px] text-[#6B7280]">{p.category_name} • {p.sku}</span>
                  <Link to={`/products/${p.slug}`} className="mt-1 font-display text-sm font-bold hover:text-[#6D5EF8]">
                    {p.name}
                  </Link>
                  <div className="mt-2 flex items-baseline gap-2 tabular-nums">
                    <span className="text-base font-bold">{formatINR(p.price)}</span>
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

          {totalPages > 1 && (
            <div className="mt-10 flex justify-center gap-2">
              {Array.from({ length: totalPages }, (_, i) => i + 1).map((pg) => (
                <button
                  key={pg}
                  type="button"
                  onClick={() => updateParam("page", String(pg))}
                  className={`h-8 w-8 rounded-full text-xs font-semibold transition ${
                    pg === page
                      ? "bg-[#6D5EF8] text-white"
                      : "border border-[#E5E7EB] text-[#6B7280] hover:border-[#6D5EF8]"
                  }`}
                >
                  {pg}
                </button>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
