import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";

export const metadata: Metadata = { title: "Workbench" };

export default function WorkbenchLayout({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
