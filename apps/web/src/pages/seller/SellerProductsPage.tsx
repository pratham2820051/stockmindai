import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { apiRequest, formatINR } from "@/services/api";
import type { Category, Product } from "@/types";

export function SellerProductsPage() {
  const qc = useQueryClient();
  const [editingId, setEditingId] = useState<number | null>(null);
  const [stockVal, setStockVal] = useState<number>(0);
  const [priceVal, setPriceVal] = useState<number>(0);

  const { data, isLoading } = useQuery<{ items: Product[] }>({
    queryKey: ["seller-products"],
    queryFn: () => apiRequest("/catalog/products?include_inactive=true&page_size=100"),
  });

  const updateMutation = useMutation({
    mutationFn: (vars: { id: number; stock_quantity?: number; price?: number; is_active?: boolean }) =>
      apiRequest(`/catalog/products/${vars.id}`, {
        method: "PATCH",
        body: JSON.stringify(vars),
      }),
    onSuccess: () => {
      setEditingId(null);
      qc.invalidateQueries({ queryKey: ["seller-products"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl font-bold">Products & SKUs</h1>
          <p className="text-xs text-[#6B7280] mt-1">Manage pricing, stock quantities, and active catalog listings</p>
        </div>
        <Link
          to="/seller/products/new"
          className="inline-flex items-center gap-1.5 rounded-xl bg-[#6D5EF8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#5B4AE6] transition"
        >
          <Plus className="h-4 w-4" /> New Product
        </Link>
      </div>

      <div className="rounded-2xl border border-[#E5E7EB] bg-white overflow-x-auto">
        {isLoading ? (
          <div className="p-6 text-sm text-[#6B7280]">Loading products...</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F7F7F5] text-[#6B7280]">
                <th className="p-3">Product</th>
                <th className="p-3">SKU</th>
                <th className="p-3">Category</th>
                <th className="p-3 text-right">Price</th>
                <th className="p-3 text-right">Stock</th>
                <th className="p-3">Status</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {(data?.items ?? []).map((p) => (
                <tr key={p.id}>
                  <td className="p-3 font-semibold">
                    <div className="flex items-center gap-3">
                      <img
                        src={p.images[0]?.url || "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=200&q=80"}
                        alt={p.name}
                        className="h-10 w-10 rounded-lg object-cover bg-[#F7F7F5] border border-[#E5E7EB] shrink-0"
                      />
                      <span>{p.name}</span>
                    </div>
                  </td>
                  <td className="p-3 text-[#6B7280]">{p.sku}</td>
                  <td className="p-3">{p.category_name}</td>
                  <td className="p-3 text-right">
                    {editingId === p.id ? (
                      <input
                        type="number"
                        value={priceVal}
                        onChange={(e) => setPriceVal(Number(e.target.value))}
                        className="w-20 rounded border border-[#E5E7EB] px-2 py-1 text-right"
                      />
                    ) : (
                      formatINR(p.price)
                    )}
                  </td>
                  <td className="p-3 text-right">
                    {editingId === p.id ? (
                      <input
                        type="number"
                        value={stockVal}
                        onChange={(e) => setStockVal(Number(e.target.value))}
                        className="w-16 rounded border border-[#E5E7EB] px-2 py-1 text-right"
                      />
                    ) : (
                      <span className={p.stock_quantity <= p.reorder_point ? "text-[#DC2626] font-bold" : ""}>
                        {p.stock_quantity}
                      </span>
                    )}
                  </td>
                  <td className="p-3">
                    <button
                      type="button"
                      onClick={() => updateMutation.mutate({ id: p.id, is_active: !p.is_active })}
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        p.is_active ? "bg-[#E6F7F5] text-[#16A394]" : "bg-gray-100 text-[#6B7280]"
                      }`}
                    >
                      {p.is_active ? "Active" : "Inactive"}
                    </button>
                  </td>
                  <td className="p-3 text-right space-x-2">
                    {editingId === p.id ? (
                      <>
                        <button
                          type="button"
                          onClick={() =>
                            updateMutation.mutate({ id: p.id, price: priceVal, stock_quantity: stockVal })
                          }
                          className="font-semibold text-[#16A394]"
                        >
                          Save
                        </button>
                        <button type="button" onClick={() => setEditingId(null)} className="text-[#6B7280]">
                          Cancel
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingId(p.id);
                          setPriceVal(Number(p.price));
                          setStockVal(p.stock_quantity);
                        }}
                        className="font-semibold text-[#6D5EF8] hover:underline"
                      >
                        Edit
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function SellerNewProductPage() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [sku, setSku] = useState("");
  const [categoryId, setCategoryId] = useState<number>(1);
  const [price, setPrice] = useState(1499);
  const [stock, setStock] = useState(30);
  const [description, setDescription] = useState("");
  const [imageUrl, setImageUrl] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  const { data: categories = [] } = useQuery<Category[]>({
    queryKey: ["categories"],
    queryFn: () => apiRequest("/catalog/categories"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest("/catalog/products", {
        method: "POST",
        body: JSON.stringify({
          name,
          sku,
          category_id: categoryId,
          price,
          stock_quantity: stock,
          description,
          image_url: imageUrl,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["seller-products"] });
      setMessage("Product created successfully!");
      setName("");
      setSku("");
    },
    onError: (err: any) => setMessage(err.message),
  });

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="font-display text-2xl font-bold">Add New Product</h1>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          createMutation.mutate();
        }}
        className="rounded-2xl border border-[#E5E7EB] bg-white p-6 space-y-4 text-sm"
      >
        <div>
          <label className="block text-xs font-semibold mb-1">Product Name</label>
          <input required value={name} onChange={(e) => setName(e.target.value)} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2" />
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold mb-1">SKU</label>
            <input required value={sku} onChange={(e) => setSku(e.target.value)} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Category</label>
            <select value={categoryId} onChange={(e) => setCategoryId(Number(e.target.value))} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2">
              {categories.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold mb-1">Price (INR)</label>
            <input type="number" required value={price} onChange={(e) => setPrice(Number(e.target.value))} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2" />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Initial Stock</label>
            <input type="number" required value={stock} onChange={(e) => setStock(Number(e.target.value))} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2" />
          </div>
        </div>
        <div>
          <label className="block text-xs font-semibold mb-1">Image URL</label>
          <input value={imageUrl} onChange={(e) => setImageUrl(e.target.value)} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2" />
        </div>
        <div>
          <label className="block text-xs font-semibold mb-1">Description</label>
          <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2" />
        </div>
        {message && <div className="text-xs font-semibold text-[#6D5EF8]">{message}</div>}
        <button type="submit" className="rounded-xl bg-[#6D5EF8] px-6 py-2.5 text-xs font-semibold text-white">
          Create Product
        </button>
      </form>
    </div>
  );
}
