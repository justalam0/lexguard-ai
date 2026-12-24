"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { saveSession } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const resp = mode === "register" ? await api.register(email, password, fullName) : await api.login(email, password);
      saveSession(resp.access_token, resp.user);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-md mx-auto px-4 py-14">
      <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm">
        <div className="flex items-center gap-2 mb-4">
          <div className="h-9 w-9 rounded-lg bg-navy-900 flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-teal-400" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-navy-900">{mode === "login" ? "Sign in" : "Create account"}</h1>
            <p className="text-xs text-slate-500">LexGuard AI • Private owner-isolated workspace</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          {mode === "register" && (
            <div>
              <label className="text-xs font-medium text-slate-700 block mb-1">Full name</label>
              <input type="text" required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Mohd Mehtab Alam" className="w-full text-sm border border-slate-300 rounded-md px-3 py-2" />
            </div>
          )}
          <div>
            <label className="text-xs font-medium text-slate-700 block mb-1">Email</label>
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" className="w-full text-sm border border-slate-300 rounded-md px-3 py-2" />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700 block mb-1">Password</label>
            <input type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Minimum 8 characters" className="w-full text-sm border border-slate-300 rounded-md px-3 py-2" />
          </div>
          {error && <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded px-3 py-2">{error}</div>}
          <button type="submit" disabled={loading} className="w-full py-2.5 rounded-md bg-navy-900 hover:bg-teal-700 text-white text-sm font-semibold transition disabled:opacity-50">
            {loading ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}
          </button>
        </form>

        <div className="mt-4 text-center text-xs text-slate-600">
          {mode === "login" ? (
            <>New here? <button type="button" onClick={() => setMode("register")} className="text-teal-700 font-semibold hover:underline">Create an account</button></>
          ) : (
            <>Already have an account? <button type="button" onClick={() => setMode("login")} className="text-teal-700 font-semibold hover:underline">Sign in</button></>
          )}
        </div>
      </div>
    </div>
  );
}
