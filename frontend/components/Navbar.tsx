"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { BarChart3, FileText, LogOut, Scale, ShieldCheck } from "lucide-react";
import { clearSession, getStoredUser } from "@/lib/auth";
import type { User } from "@/lib/types";

export default function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    setUser(getStoredUser());
  }, [pathname]);

  function handleLogout() {
    clearSession();
    setUser(null);
    router.push("/login");
  }

  const navItem = (href: string, label: string, icon: React.ReactNode) => {
    const active = pathname === href || (href !== "/" && pathname.startsWith(href));
    return (
      <Link
        href={href}
        className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition ${
          active ? "bg-teal-700 text-white" : "text-slate-200 hover:bg-navy-800 hover:text-white"
        }`}
      >
        {icon}
        {label}
      </Link>
    );
  };

  return (
    <header className="bg-navy-900 border-b border-navy-700 text-white sticky top-0 z-40">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
        <Link href="/" className="flex items-center gap-2.5 shrink-0">
          <div className="h-8 w-8 rounded-lg bg-teal-600 flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-white" />
          </div>
          <div className="leading-tight">
            <div className="font-bold text-sm tracking-tight">LexGuard AI</div>
            <div className="text-[10px] text-slate-300">By Mohd Mehtab Alam</div>
          </div>
        </Link>

        <nav className="hidden sm:flex items-center gap-1">
          {navItem("/", "Documents", <FileText className="w-4 h-4" />)}
          {navItem("/policy", "Policy Sources", <Scale className="w-4 h-4" />)}
          {navItem("/evaluation", "Evaluation", <BarChart3 className="w-4 h-4" />)}
        </nav>

        <div className="flex items-center gap-3 text-sm">
          {user ? (
            <>
              <span className="hidden sm:inline text-slate-300 text-xs">{user.full_name}</span>
              <button
                type="button"
                onClick={handleLogout}
                className="flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-600 text-slate-200 hover:bg-navy-800 text-xs"
              >
                <LogOut className="w-3.5 h-3.5" />
                Sign out
              </button>
            </>
          ) : (
            <Link
              href="/login"
              className="px-3 py-1.5 rounded-md bg-teal-600 hover:bg-teal-700 text-white text-xs font-medium"
            >
              Sign in
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
