import React, { useState } from "react";
import { Link, Outlet, useNavigate } from "react-router-dom";
import { Search, ShoppingBag, Sparkles, User as UserIcon, LayoutDashboard, LogOut } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/hooks/useAuth";
import { useCart } from "@/hooks/useCart";
import { LanguageSelector } from "@/components/LanguageSelector";
import { ShoppingAssistantWidget } from "@/features/storefront/ShoppingAssistantWidget";

export function StorefrontLayout() {
  const { t } = useTranslation();
  const { user, logout } = useAuth();
  const { cart } = useCart();
  const [search, setSearch] = useState("");
  const navigate = useNavigate();

  const onSearch = (e: React.FormEvent) => {
    e.preventDefault();
    navigate(search.trim() ? `/shop?search=${encodeURIComponent(search.trim())}` : "/shop");
  };

  return (
    <div className="min-h-screen flex flex-col bg-white text-[#171717] overflow-x-hidden">
      <div className="bg-[#171717] text-white text-xs py-1.5 px-4 text-center">
        Free shipping across India on orders above ₹999 •{" "}
        <span className="text-[#C4B5FD] font-medium">Demo Storefront powered by StockMind AI</span>
      </div>

      <header className="sticky top-0 z-40 border-b border-[#E5E7EB] bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 sm:gap-4 px-3 py-3 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5 shrink-0">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#6D5EF8] text-white shadow-sm">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <span className="font-display text-lg font-bold tracking-tight text-[#171717]">
                StockMind <span className="text-[#6D5EF8]">AI</span>
              </span>
              <p className="hidden sm:block text-[10px] text-[#6B7280] leading-none">
                {t("tagline")}
              </p>
            </div>
          </Link>

          <form onSubmit={onSearch} className="hidden md:flex flex-1 max-w-md relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#6B7280]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t("searchPlaceholder")}
              className="w-full rounded-full border border-[#E5E7EB] bg-[#F7F7F5] py-2 pl-9 pr-4 text-sm outline-none focus:border-[#6D5EF8] focus:bg-white transition"
            />
          </form>

          <nav className="flex items-center gap-3">
            <Link
              to="/shop"
              className="text-sm font-medium text-[#171717] hover:text-[#6D5EF8] transition px-2 py-1"
            >
              {t("shop")}
            </Link>

            {user?.role === "seller" || user?.role === "admin" ? (
              <Link
                to="/seller"
                className="inline-flex items-center gap-1.5 rounded-full bg-[#EFEFFD] px-3 py-1.5 text-xs font-semibold text-[#6D5EF8] hover:bg-[#6D5EF8] hover:text-white transition"
              >
                <LayoutDashboard className="h-3.5 w-3.5" />
                {t("sellerOs")}
              </Link>
            ) : (
              <Link
                to="/login?role=seller"
                className="hidden sm:inline-flex items-center gap-1.5 rounded-full border border-[#E5E7EB] px-3 py-1.5 text-xs font-medium text-[#6B7280] hover:border-[#6D5EF8] hover:text-[#6D5EF8] transition"
              >
                <LayoutDashboard className="h-3.5 w-3.5" />
                {t("sellerOs")}
              </Link>
            )}

            <div className="hidden sm:block">
              <LanguageSelector />
            </div>

            <Link
              to="/cart"
              className="relative inline-flex items-center justify-center rounded-full border border-[#E5E7EB] p-2 hover:border-[#6D5EF8] transition"
              aria-label="Cart"
            >
              <ShoppingBag className="h-4 w-4 text-[#171717]" />
              {(cart?.item_count ?? 0) > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#6D5EF8] px-1 text-[10px] font-bold text-white">
                  {cart?.item_count}
                </span>
              )}
            </Link>

            {user ? (
              <div className="flex items-center gap-2">
                <Link
                  to="/account"
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#F7F7F5] px-3 py-1.5 text-xs font-medium text-[#171717] hover:bg-[#EFEFFD] transition"
                >
                  <UserIcon className="h-3.5 w-3.5 text-[#6D5EF8]" />
                  <span className="hidden sm:inline">{user.full_name.split(" ")[0]}</span>
                </Link>
                <button
                  type="button"
                  onClick={logout}
                  className="rounded-full p-1.5 text-[#6B7280] hover:text-[#DC2626] transition"
                  title={t("logout")}
                >
                  <LogOut className="h-4 w-4" />
                </button>
              </div>
            ) : (
              <Link
                to="/login"
                className="rounded-full bg-[#6D5EF8] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#5B4AE6] transition"
              >
                {t("login")}
              </Link>
            )}
          </nav>
        </div>
      </header>

      <main className="flex-1">
        <Outlet />
      </main>

      <footer className="border-t border-[#E5E7EB] bg-[#F7F7F5] mt-16">
        <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 grid grid-cols-1 md:grid-cols-3 gap-8 text-sm">
          <div>
            <div className="flex items-center gap-2 font-display text-base font-bold">
              <Sparkles className="h-4 w-4 text-[#6D5EF8]" />
              StockMind AI
            </div>
            <p className="mt-2 text-[#6B7280] text-xs leading-relaxed">
              {t("tagline")} Built for Indian D2C fashion & lifestyle brands with return-aware inventory intelligence and multilingual voice AI.
            </p>
          </div>
          <div>
            <h4 className="font-semibold text-xs uppercase tracking-wider text-[#6B7280]">Explore</h4>
            <ul className="mt-3 space-y-2 text-xs">
              <li><Link to="/shop" className="hover:text-[#6D5EF8]">All Collections</Link></li>
              <li><Link to="/shop?category=kurtas-ethnic" className="hover:text-[#6D5EF8]">Kurtas & Ethnic</Link></li>
              <li><Link to="/shop?category=sarees-drapes" className="hover:text-[#6D5EF8]">Sarees & Drapes</Link></li>
              <li><Link to="/account/orders" className="hover:text-[#6D5EF8]">Track Orders</Link></li>
            </ul>
          </div>
          <div>
            <h4 className="font-semibold text-xs uppercase tracking-wider text-[#6B7280]">Seller Operating System</h4>
            <ul className="mt-3 space-y-2 text-xs text-[#6B7280]">
              <li><Link to="/seller" className="hover:text-[#6D5EF8]">Seller Dashboard</Link></li>
              <li><Link to="/seller/forecasting" className="hover:text-[#6D5EF8]">AI Demand Forecasting</Link></li>
              <li><Link to="/seller/recommendations" className="hover:text-[#6D5EF8]">Return-Aware Replenishment</Link></li>
              <li><Link to="/seller/copilot" className="hover:text-[#6D5EF8]">Multilingual StockMind Copilot</Link></li>
            </ul>
          </div>
        </div>
      </footer>

      <ShoppingAssistantWidget />
    </div>
  );
}
