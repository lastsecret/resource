export async function GET(
  _request: Request,
  { params }: { params: Promise<{ side: string; path: string[] }> },
) {
  const { side, path } = await params;
  if (side !== "a" && side !== "b") return new Response(null, { status: 404 });
  switch (path.join("/")) {
    case "api/health":
      return Response.json({ status: "UP", service: "catalog" });
    case "api/products":
      return Response.json({ items: [{ id: 101, name: "Field Notebook", price: side === "a" ? 320 : 350 }] });
    case "api/products/101":
      return Response.json({ id: 101, name: "Field Notebook", updatedAt: side === "a" ? "2026-12-12" : "2026-12-14" });
    case "api/categories":
      return Response.json({ items: ["Stationery", "Office"] });
    case "api/inventory/101":
      return Response.json({ sku: "NOTE-101", inStock: true, quantity: 25 });
    default:
      return Response.json({ error: "Not found" }, { status: 404 });
  }
}
