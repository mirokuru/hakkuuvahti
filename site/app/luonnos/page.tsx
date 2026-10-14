import type { Metadata } from "next";
import { LuonnosSivu } from "./Sivu";

export const metadata: Metadata = { title: "Luonnos A" };
export default function Page() { return <LuonnosSivu mode="halytykset" />; }
