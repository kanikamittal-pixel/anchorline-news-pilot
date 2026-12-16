import { notFound } from "next/navigation";
import { tokenOk } from "@/lib/data";
import { OperatorView } from "@/components/operator";
export const dynamic = "force-dynamic";

export default async function Karthik({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  if (!tokenOk("karthik", token)) notFound();
  return OperatorView();
}
