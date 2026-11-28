import React, { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const isSellerMode = params.get("role") === "seller";

  const isDev = import.meta.env.DEV;
  const [email, setEmail] = useState(isDev ? (isSellerMode ? "seller@stockmind.ai" : "customer@stockmind.ai") : "");
  const [password, setPassword] = useState(isDev ? (isSellerMode ? "Seller@123" : "Customer@123") : "");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const user = await login(email, password);
      if (user.role === "seller" || user.role === "admin") {
        navigate("/seller");
      } else {
        navigate("/account");
      }
    } catch (err: any) {
      setError(err.message || "Invalid credentials");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-14">
      <div className="rounded-3xl border border-[#E5E7EB] bg-white p-8 shadow-xs">
        <div className="flex items-center gap-2 text-[#6D5EF8] font-display font-bold text-lg">
          <Sparkles className="h-5 w-5" />
          Sign in to StockMind AI
        </div>
        <p className="mt-1 text-xs text-[#6B7280]">
          Use demo credentials below or sign in with your registered account.
        </p>

        {isDev && (
          <div className="mt-4 flex gap-2">
            <button
              type="button"
              onClick={() => {
                setEmail("customer@stockmind.ai");
                setPassword("Customer@123");
              }}
              className="flex-1 rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] py-1.5 text-xs font-semibold hover:border-[#6D5EF8]"
            >
              Demo Customer
            </button>
            <button
              type="button"
              onClick={() => {
                setEmail("seller@stockmind.ai");
                setPassword("Seller@123");
              }}
              className="flex-1 rounded-xl border border-[#E5E7EB] bg-[#EFEFFD] py-1.5 text-xs font-semibold text-[#6D5EF8] hover:border-[#6D5EF8]"
            >
              Demo Seller OS
            </button>
          </div>
        )}

        <form onSubmit={onSubmit} className="mt-6 space-y-4">
          <div>
            <label className="block text-xs font-semibold mb-1">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2 text-sm outline-none focus:border-[#6D5EF8]"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2 text-sm outline-none focus:border-[#6D5EF8]"
            />
          </div>
          {error && <div className="text-xs text-[#DC2626] bg-red-50 p-2.5 rounded-xl">{error}</div>}
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-[#6D5EF8] py-2.5 text-sm font-semibold text-white hover:bg-[#5B4AE6] transition"
          >
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-[#6B7280]">
          New shopper?{" "}
          <Link to="/register" className="font-semibold text-[#6D5EF8] hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}
