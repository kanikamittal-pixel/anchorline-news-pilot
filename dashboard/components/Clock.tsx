"use client";
import { useEffect, useState } from "react";
export default function Clock() {
  const [t, setT] = useState("");
  useEffect(() => { const f = () => setT(new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })); f(); const i = setInterval(f, 15000); return () => clearInterval(i); }, []);
  return <span>{t}</span>;
}
