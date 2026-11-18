import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ClerkProvider } from "@clerk/react";
import { trTR, enUS } from "@clerk/localizations";
import { useLang } from "../../lib/i18n";

const brand = (base, signIn, signUp) => ({
  ...base,
  signIn: { ...base.signIn, start: { ...base.signIn?.start, title: signIn, titleCombined: signIn } },
  signUp: { ...base.signUp, start: { ...base.signUp?.start, title: signUp, titleCombined: signUp } },
});
const TR = brand(trTR, "Marcofy'a giriş yapın", "Marcofy hesabı oluşturun");
const EN = brand(enUS, "Sign in to Marcofy", "Create your Marcofy account");

const appearance = {
  variables: {
    colorPrimary: "#0066ff",
    colorPrimaryForeground: "#ffffff",
    fontFamily: "'Plus Jakarta Sans', system-ui, sans-serif",
    borderRadius: "0.5rem",
  },
};

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

export default function ClerkAuthProvider({ children }) {
  const navigate = useNavigate();
  const { lang } = useLang();
  const [config, setConfig] = useState(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async (attempt = 0) => {
      try {
        const cfg = await (await fetch(`${BACKEND_URL}/api/clerk/config`)).json();
        if (cfg.enabled) return cancelled || setConfig(cfg);
      } catch {}
      if (cancelled) return;
      if (attempt >= 20) return setUnavailable(true);
      setTimeout(() => load(attempt + 1), 1500);
    };
    load();
    return () => { cancelled = true; };
  }, []);

  if (unavailable) return <p style={{ padding: 24 }}>Giriş şu anda kullanılamıyor. Lütfen sayfayı yenileyin.</p>;
  if (!config) return null;
  return (
    <ClerkProvider
      publishableKey={config.publishable_key}
      proxyUrl={config.proxy_url || undefined}
      appearance={appearance}
      localization={lang === "en" ? EN : TR}
      routerPush={(to) => navigate(to)}
      routerReplace={(to) => navigate(to, { replace: true })}
      signInUrl="/sign-in"
      signUpUrl="/sign-up"
      signInFallbackRedirectUrl="/"
      signUpFallbackRedirectUrl="/"
      afterSignOutUrl="/"
    >
      {children}
    </ClerkProvider>
  );
}
