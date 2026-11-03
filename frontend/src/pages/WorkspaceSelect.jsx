import { useNavigate, useSearchParams } from "react-router-dom";
import { UserButton } from "@clerk/react";
import { Building2, Briefcase, ArrowRight } from "lucide-react";
import { useWorkspace } from "../lib/workspace";
import { ROLE_LABELS } from "../lib/labels";

export default function WorkspaceSelect() {
  const { me, select, error } = useWorkspace();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const revoked = params.get("revoked") === "1";
  if (error) return <div className="p-10 text-sm text-red-400" data-testid="workspace-error">{error}</div>;
  if (!me) return <div className="p-10 text-sm text-muted-foreground">Yükleniyor…</div>;
  const choose = (m) => {
    select(m.id);
    navigate(m.side === "client" ? "/c/home" : "/a/overview");
  };
  return (
    <div className="min-h-screen grain flex flex-col items-center justify-center p-6">
      <div className="absolute top-4 right-4"><UserButton /></div>
      <div className="w-full max-w-xl fade-up">
        <p className="text-xs uppercase tracking-[0.2em] text-primary mb-2">Blacklion Operations</p>
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight mb-2">Çalışma alanı seçin</h1>
        <p className="text-sm text-muted-foreground mb-8">{me.user.email} olarak giriş yaptınız.</p>
        {revoked && (
          <div className="border border-red-500/40 bg-red-500/5 rounded-xl p-5 mb-6" data-testid="workspace-revoked">
            <h3 className="font-semibold mb-1">Bu çalışma alanına erişiminiz yok</h3>
            <p className="text-sm text-muted-foreground">Açık olduğunuz çalışma alanı kaldırıldı veya erişiminiz kapatıldı.</p>
          </div>
        )}
        {me.memberships.length === 0 ? (
          <div className="border rounded-xl p-8 bg-card" data-testid="no-access">
            <h3 className="font-semibold mb-2">Henüz bir çalışma alanına erişiminiz yok</h3>
            <p className="text-sm text-muted-foreground">Bu platform yalnızca davetle kullanılabilir. Ajans yöneticinizden bu e-posta adresine davet göndermesini isteyin. Davet edildiyseniz, davetin gönderildiği e-posta adresiyle giriş yaptığınızdan emin olun.</p>
          </div>
        ) : (
          <div className="space-y-3">
            {me.memberships.map((m) => (
              <button key={m.id} onClick={() => choose(m)} data-testid={`workspace-option-${m.id}`}
                className="w-full flex items-center gap-4 border rounded-xl p-5 bg-card hover:border-primary transition-colors text-left group">
                <div className="w-11 h-11 rounded-lg bg-secondary grid place-items-center">
                  {m.side === "client" ? <Building2 className="w-5 h-5 text-sky-400" /> : <Briefcase className="w-5 h-5 text-primary" />}
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-[10px] uppercase tracking-wider text-muted-foreground">{m.side === "client" ? "Müşteri Portalı" : "Ajans Çalışma Alanı"}</p>
                  <p className="font-semibold truncate">{m.client_name || m.agency_name}</p>
                  <p className="text-xs text-primary">{ROLE_LABELS[m.role]}</p>
                </div>
                <ArrowRight className="w-4 h-4 text-muted-foreground group-hover:translate-x-1 transition-transform" />
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
