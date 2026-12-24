import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Droplets, Loader2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export const LoginPage: React.FC = () => {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const u =
        mode === 'login'
          ? await login(email, password)
          : await register({ full_name: fullName, email, phone: phone || undefined, password });
      navigate(u.role === 'admin' ? '/admin' : '/');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-md space-y-6 py-4">
      <div className="rounded-3xl border border-slate-200 bg-white p-7 shadow-sm">
        <div className="mb-5 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-civic-900 text-white">
            <Droplets className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-extrabold text-civic-900">
              {mode === 'login' ? 'Sign in to PAANI ALERT' : 'Create Citizen Account'}
            </h1>
            <p className="text-xs text-slate-500">Protected by JWT authentication & salted hashing</p>
          </div>
        </div>

        <div className="mb-5 grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-xs font-bold">
          <button
            type="button"
            onClick={() => setMode('login')}
            className={`rounded-lg py-2 ${mode === 'login' ? 'bg-white text-civic-900 shadow-xs' : 'text-slate-500'}`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode('register')}
            className={`rounded-lg py-2 ${mode === 'register' ? 'bg-white text-civic-900 shadow-xs' : 'text-slate-500'}`}
          >
            Register
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === 'register' && (
            <>
              <input
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Full Name"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
              />
              <input
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="Phone (optional)"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
              />
            </>
          )}
          <input
            required
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Email address"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
          />
          <input
            required
            type="password"
            minLength={mode === 'register' ? 8 : 1}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-sky-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-civic-900 py-3 text-sm font-bold text-white hover:bg-civic-800 disabled:opacity-60"
          >
            {loading && <Loader2 className="h-4 w-4 animate-spin" />}
            {mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>

        {mode === 'login' && (
          <div className="mt-5 rounded-xl border border-sky-100 bg-sky-50 p-3.5 text-[11px] text-slate-700">
            <div className="mb-1.5 font-bold uppercase text-civic-900">Hackathon Demo Accounts</div>
            <div className="space-y-1">
              <div>
                <strong>Admin:</strong> <code>admin@paanialert.pk</code> / <code>AdminPaani2026!</code>
              </div>
              <div>
                <strong>Citizen:</strong> <code>citizen@paanialert.pk</code> / <code>CitizenPaani2026!</code>
              </div>
            </div>
            <div className="mt-2 flex gap-2">
              <button
                type="button"
                onClick={() => {
                  setEmail('admin@paanialert.pk');
                  setPassword('AdminPaani2026!');
                }}
                className="rounded-lg bg-white px-2.5 py-1 font-bold text-civic-900 shadow-xs hover:bg-sky-100"
              >
                Fill Admin
              </button>
              <button
                type="button"
                onClick={() => {
                  setEmail('citizen@paanialert.pk');
                  setPassword('CitizenPaani2026!');
                }}
                className="rounded-lg bg-white px-2.5 py-1 font-bold text-slate-700 shadow-xs hover:bg-slate-100"
              >
                Fill Citizen
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
