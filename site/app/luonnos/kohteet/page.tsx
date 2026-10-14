import type { Metadata } from "next";
import { LuonnosSivu } from "../Sivu";

export const metadata: Metadata = { title: "Luonnos B" };
export default function Page() { return <LuonnosSivu mode="kohteet" />; }
