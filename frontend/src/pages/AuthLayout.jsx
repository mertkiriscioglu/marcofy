import { LayoutGrid, Sparkles, Handshake } from "lucide-react";

const HIGHLIGHTS = [
  { icon: LayoutGrid, title: "Daha az karmaşa. Daha fazla kontrol.",
    text: "Müşterilerinizi, projelerinizi, kampanyalarınızı, görevlerinizi ve ekiplerinizi tek merkezden yönetin. Marcofy ile tüm süreçlerinizi kolayca planlayın, takip edin ve operasyonlarınızda tam görünürlük sağlayın." },
  { icon: Sparkles, title: "Rutin işleri azaltın. Yaratıcılığa odaklanın.",
    text: "Yapay zekâ destekli planlama, içerik üretimi ve iş akışı otomasyonlarıyla zaman kazanın. Tekrarlayan süreçleri kolaylaştırın, ekiplerinizin verimliliğini artırın ve daha kısa sürede daha fazla değer üretin." },
  { icon: Handshake, title: "Müşterilerinizle Daha Güçlü İş Birliği Kurun",
    text: "Müşterilerinizi iş süreçlerine dahil edin; brief, revize, onay ve raporlamayı tek noktada yönetin. İletişimi güçlendirin, teslim süreçlerini hızlandırın ve müşteri memnuniyetini artırın." },
];


export default function AuthLayout({ children }) {
  return (
    <div className="min-h-screen grid lg:grid-cols-2 grain">
      <div className="hidden lg:flex flex-col justify-between gap-8 p-12 border-r bg-gradient-to-b from-[#0a1a4a] via-[#070d24] to-black text-white relative overflow-hidden">
        <div className="absolute -right-32 -top-32 w-[28rem] h-[28rem] rounded-full bg-[#1e3a8a]/30 blur-3xl" />
        <img src="/brand/marcofy-logo.webp" alt="Marcofy" className="h-12 w-auto relative self-start" data-testid="auth-brand-logo" />
        <div className="relative space-y-6 max-w-xl">
          <h1 className="text-4xl 2xl:text-5xl font-extrabold tracking-tight leading-[1.05]">
            Yapay Zekâ Destekli Yeni Nesil <span className="text-primary">Pazarlama Operasyon ve Yönetim Platformu</span>
          </h1>
          <p className="text-zinc-400">Ajans ekibi, müşteri ekipleri ve serbest çalışanlar için güvenli, izole çalışma alanı.</p>
          <div className="space-y-3" data-testid="auth-highlights">
            {HIGHLIGHTS.map(({ icon: Icon, title, text }, i) => (
              <div key={title} className="flex gap-3 rounded-xl border border-white/10 bg-white/[0.04] backdrop-blur-sm p-4 hover:border-primary/50 hover:bg-white/[0.07] transition-colors" data-testid={`auth-highlight-${i}`}>
                <div className="w-9 h-9 rounded-lg bg-primary/15 grid place-items-center shrink-0"><Icon className="w-[18px] h-[18px] text-primary" /></div>
                <div>
                  <p className="font-heading font-bold text-[15px] text-white">{title}</p>
                  <p className="text-[13px] leading-snug text-zinc-400 mt-1">{text}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="relative space-y-1">
          <p className="text-xs text-zinc-500">Yalnızca davet edilen kullanıcılar çalışma alanlarına erişebilir.</p>
          <p className="text-xs text-zinc-500" data-testid="auth-group-note">
            Marcofy is member of Blacklion IT Marketing Agency Group ®{" "}
            <a href="https://www.blacklionarts.com" target="_blank" rel="noopener noreferrer" className="text-zinc-300 hover:text-white transition-colors" data-testid="auth-group-link">www.blacklionarts.com</a>
          </p>
        </div>
      </div>
      <div className="flex flex-col items-center justify-center p-6 gap-6">
        <div className="lg:hidden text-center">
          <div className="flex items-center justify-center gap-2 mb-1">
            <img src="/brand/marcofy-mark-small.png" alt="" className="h-9 w-auto" />
            <p className="font-heading font-bold text-2xl">Marcofy</p>
          </div>
          <p className="text-xs text-muted-foreground">Yalnızca davet edilen kullanıcılar erişebilir.</p>
        </div>
        {children}
      </div>
    </div>
  );
}
