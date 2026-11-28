import { useEffect } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BadgePercent,
  BarChart3,
  Boxes,
  Bot,
  LayoutDashboard,
  LogOut,
  Megaphone,
  Package,
  RotateCcw,
  Settings,
  ShoppingBag,
  Sparkles,
  Store,
  TrendingUp,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/hooks/useAuth";
import { LanguageSelector } from "@/components/LanguageSelector";
import { CopilotWidget } from "@/features/copilot/CopilotWidget";

export function SellerLayout() {
  const { t } = useTranslation();
  const { user, loading, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    if (!loading && (!user || (user.role !== "seller" && user.role !== "admin"))) {
      navigate("/login?role=seller");
    }
  }, [loading, user, navigate]);

  if (loading || !user || (user.role !== "seller" && user.role !== "admin")) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F7F5] text-sm text-[#6B7280]">
        Verifying seller access...
      </div>
    );
  }

  const navItems = [
    { to: "/seller", label: t("overview"), icon: LayoutDashboard, end: true },
    { to: "/seller/products", label: t("products"), icon: Package },
    { to: "/seller/orders", label: t("orders"), icon: ShoppingBag },
    { to: "/seller/inventory", label: t("inventory"), icon: Boxes },
    { to: "/seller/analytics", label: t("salesIntel"), icon: BarChart3 },
    { to: "/seller/forecasting", label: t("forecasting"), icon: TrendingUp },
    { to: "/seller/returns", label: t("returns"), icon: RotateCcw },
    { to: "/seller/recommendations", label: t("recommendations"), icon: Sparkles },
    { to: "/seller/pricing", label: "AI Pricing Advisor", icon: BadgePercent },
    { to: "/seller/marketing", label: "Marketing Studio", icon: Megaphone },
    { to: "/seller/copilot", label: t("copilot"), icon: Bot },
    { to: "/seller/settings", label: t("settings"), icon: Settings },
  ];

  return (
    <div className="min-h-screen flex bg-[#F7F7F5] text-[#171717]">
      <aside className="hidden lg:flex w-64 flex-col border-r border-[#E5E7EB] bg-white">
        <div className="flex items-center gap-2.5 border-b border-[#E5E7EB] px-5 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#6D5EF8] text-white">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <div className="font-display text-base font-bold leading-tight">
              StockMind <span className="text-[#6D5EF8]">OS</span>
            </div>
            <div className="text-[11px] text-[#6B7280]">Seller Intelligence</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition ${
                    isActive
                      ? "bg-[#EFEFFD] text-[#6D5EF8]"
                      : "text-[#6B7280] hover:bg-[#F7F7F5] hover:text-[#171717]"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-[#E5E7EB] p-3 space-y-2">
          <Link
            to="/"
            className="flex items-center gap-2 rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs font-medium text-[#171717] hover:border-[#6D5EF8] transition"
          >
            <Store className="h-3.5 w-3.5 text-[#6D5EF8]" />
            View Customer Storefront
          </Link>
          <button
            type="button"
            onClick={() => {
              logout();
              navigate("/login");
            }}
            className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-[#DC2626] hover:bg-red-50 transition"
          >
            <LogOut className="h-3.5 w-3.5" />
            {t("logout")}
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-[#E5E7EB] bg-white px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <Link to="/seller" className="lg:hidden font-display font-bold text-[#6D5EF8]">
              StockMind OS
            </Link>
            <span className="hidden sm:inline-flex items-center rounded-full bg-[#E6F7F5] px-2.5 py-0.5 text-xs font-medium text-[#16A394]">
              Single-Seller D2C Mode
            </span>
          </div>
          <div className="flex items-center gap-3">
            <LanguageSelector />
            <div className="text-right hidden sm:block">
              <div className="text-xs font-semibold">{user.full_name}</div>
              <div className="text-[11px] text-[#6B7280]">{user.email}</div>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>

      {location.pathname !== "/seller/copilot" && <CopilotWidget />}
    </div>
  );
}
