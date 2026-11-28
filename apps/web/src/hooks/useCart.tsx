import React, { createContext, useContext } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/services/api";
import type { Cart } from "@/types";

interface CartContextValue {
  cart: Cart | undefined;
  isLoading: boolean;
  addToCart: (productId: number, variantId?: number | null, quantity?: number) => Promise<void>;
  updateQuantity: (itemId: number, quantity: number) => Promise<void>;
  removeItem: (itemId: number) => Promise<void>;
  refreshCart: () => void;
}

const CartContext = createContext<CartContextValue | null>(null);

export function CartProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();

  const { data: cart, isLoading } = useQuery<Cart>({
    queryKey: ["cart"],
    queryFn: () => apiRequest<Cart>("/cart"),
  });

  const addMutation = useMutation({
    mutationFn: (vars: { productId: number; variantId?: number | null; quantity: number }) =>
      apiRequest<Cart>("/cart/items", {
        method: "POST",
        body: JSON.stringify({
          product_id: vars.productId,
          variant_id: vars.variantId ?? null,
          quantity: vars.quantity,
        }),
      }),
    onSuccess: (updated) => qc.setQueryData(["cart"], updated),
  });

  const updateMutation = useMutation({
    mutationFn: (vars: { itemId: number; quantity: number }) =>
      apiRequest<Cart>(`/cart/items/${vars.itemId}`, {
        method: "PATCH",
        body: JSON.stringify({ quantity: vars.quantity }),
      }),
    onSuccess: (updated) => qc.setQueryData(["cart"], updated),
  });

  const removeMutation = useMutation({
    mutationFn: (itemId: number) =>
      apiRequest<Cart>(`/cart/items/${itemId}`, { method: "DELETE" }),
    onSuccess: (updated) => qc.setQueryData(["cart"], updated),
  });

  return (
    <CartContext.Provider
      value={{
        cart,
        isLoading,
        addToCart: async (productId, variantId = null, quantity = 1) => {
          await addMutation.mutateAsync({ productId, variantId, quantity });
        },
        updateQuantity: async (itemId, quantity) => {
          await updateMutation.mutateAsync({ itemId, quantity });
        },
        removeItem: async (itemId) => {
          await removeMutation.mutateAsync(itemId);
        },
        refreshCart: () => qc.invalidateQueries({ queryKey: ["cart"] }),
      }}
    >
      {children}
    </CartContext.Provider>
  );
}

export function useCart() {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error("useCart must be used inside CartProvider");
  return ctx;
}
