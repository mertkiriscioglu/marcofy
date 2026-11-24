export default function AuthLayout({ children }) {
  return (
    <div className="min-h-screen grid lg:grid-cols-2 grain">
      <div className="hidden lg:flex flex-col justify-between p-12 border-r bg-gradient-to-b from-[#0a1a4a] via-[#070d24] to-black text-white relative overflow-hidden">
        <div className="absolute -right-32 -top-32 w-[28rem] h-[28rem] rounded-full bg-[#1e3a8a]/30 blur-3xl" />
        <img src="/brand/marcofy-logo.webp" alt="Marcofy" className="h-12 w-auto relative self-start" data-testid="auth-brand-logo" />
        <div className="relative space-y-6 max-w-lg">
          <h1 className="text-4xl xl:text-5xl font-extrabold tracking-tight leading-[1.05]">
            Yapay Zekâ Destekli Yeni Nesil <span className="text-primary">Pazarlama Operasyon ve Yönetim Platformu</span>
          </h1>
          <p className="text-zinc-400">Ajans ekibi, müşteri ekipleri ve serbest çalışanlar için güvenli, izole çalışma alanı.</p>
          <div className="grid grid-cols-3 gap-3 text-sm">
            {[["SLA", "Mesai saatine göre sayaç"], ["v1 → v2", "Versiyonlu onay"], ["0", "Müşteriler arası veri sızıntısı"]].map(([a, b]) => (
              <div key={a} className="border border-white/10 rounded-lg p-3 bg-white/5">
                <p className="font-mono font-bold text-primary">{a}</p>
                <p className="text-xs text-zinc-400 mt-1">{b}</p>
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
