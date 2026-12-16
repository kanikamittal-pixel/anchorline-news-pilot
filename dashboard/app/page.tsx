import { OperatorView } from "@/components/operator";
export const dynamic = "force-dynamic";

// Landing page opens on the full-detail operator view; the nav bar switches to the Family / Mr Anand views.
export default function Home() { return OperatorView(); }
