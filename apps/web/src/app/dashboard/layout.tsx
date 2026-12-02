import { Sidebar } from "@/components/sidebar";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col lg:flex-row" style={{ background: "var(--sirius-bg)" }}>
      <Sidebar />
      <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-8">{children}</main>
    </div>
  );
}
