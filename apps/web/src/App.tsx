import { BrowserRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "@/hooks/useAuth";
import { CartProvider } from "@/hooks/useCart";
import { StorefrontLayout } from "@/layouts/StorefrontLayout";
import { SellerLayout } from "@/layouts/SellerLayout";
import { HomePage } from "@/pages/HomePage";
import { ShopPage } from "@/pages/ShopPage";
import { ProductDetailPage } from "@/pages/ProductDetailPage";
import { CartPage } from "@/pages/CartPage";
import { CheckoutPage } from "@/pages/CheckoutPage";
import { OrderConfirmationPage } from "@/pages/OrderConfirmationPage";
import { LoginPage } from "@/pages/LoginPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { AccountOrdersPage, AccountPage, OrderDetailPage } from "@/pages/AccountPage";
import { SellerOverviewPage } from "@/pages/seller/SellerOverviewPage";
import { SellerNewProductPage, SellerProductsPage } from "@/pages/seller/SellerProductsPage";
import { SellerOrdersPage } from "@/pages/seller/SellerOrdersPage";
import { SellerInventoryPage } from "@/pages/seller/SellerInventoryPage";
import { SellerAnalyticsPage } from "@/pages/seller/SellerAnalyticsPage";
import { SellerForecastingPage } from "@/pages/seller/SellerForecastingPage";
import { SellerReturnsPage } from "@/pages/seller/SellerReturnsPage";
import { SellerRecommendationsPage } from "@/pages/seller/SellerRecommendationsPage";
import { SellerPricingPage } from "@/pages/seller/SellerPricingPage";
import { SellerMarketingPage } from "@/pages/seller/SellerMarketingPage";
import { SellerCopilotPage, SellerSettingsPage } from "@/pages/seller/SellerCopilotPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: 1,
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <CartProvider>
          <BrowserRouter>
            <Routes>
              {/* Customer Storefront Routes */}
              <Route element={<StorefrontLayout />}>
                <Route path="/" element={<HomePage />} />
                <Route path="/shop" element={<ShopPage />} />
                <Route path="/products/:slug" element={<ProductDetailPage />} />
                <Route path="/cart" element={<CartPage />} />
                <Route path="/checkout" element={<CheckoutPage />} />
                <Route path="/order-confirmation/:id" element={<OrderConfirmationPage />} />
                <Route path="/login" element={<LoginPage />} />
                <Route path="/register" element={<RegisterPage />} />
                <Route path="/account" element={<AccountPage />} />
                <Route path="/account/orders" element={<AccountOrdersPage />} />
                <Route path="/account/orders/:id" element={<OrderDetailPage />} />
              </Route>

              {/* Protected Seller OS Routes */}
              <Route path="/seller" element={<SellerLayout />}>
                <Route index element={<SellerOverviewPage />} />
                <Route path="products" element={<SellerProductsPage />} />
                <Route path="products/new" element={<SellerNewProductPage />} />
                <Route path="orders" element={<SellerOrdersPage />} />
                <Route path="inventory" element={<SellerInventoryPage />} />
                <Route path="analytics" element={<SellerAnalyticsPage />} />
                <Route path="forecasting" element={<SellerForecastingPage />} />
                <Route path="returns" element={<SellerReturnsPage />} />
                <Route path="recommendations" element={<SellerRecommendationsPage />} />
                <Route path="pricing" element={<SellerPricingPage />} />
                <Route path="marketing" element={<SellerMarketingPage />} />
                <Route path="copilot" element={<SellerCopilotPage />} />
                <Route path="settings" element={<SellerSettingsPage />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </CartProvider>
      </AuthProvider>
    </QueryClientProvider>
  );
}
