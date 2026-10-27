export default function AuthLayout({ children }) {
  return (
    <div className="min-h-screen grid lg:grid-cols-2 grain">
      <div className="hidden lg:flex flex-col justify-between p-12 border-r bg-[#0b0b0d] text-white relative overflow-hidden">
        <div className="absolute -right-32 -top-32 w-[28rem] h-[28rem] rounded-full bg-primary/10 blur-3xl" />
        <div className="flex items-center gap-3 relative">
          <div className="w-10 h-10 rounded-md bg-primary text-primary-foreground grid place-items-center font-heading font-extrabold text-lg">B</div>
          <div>
            <p className="font-heading font-bold text-lg leading-tight">Blacklion</p>
            <p className="text-[11px] uppercase tracking-[0.25em] text-muted-foreground">Operations</p>
          </div>
        </div>
        <div className="relative space-y-6 max-w-lg">
          <h1 className="text-4xl xl:text-5xl font-extrabold tracking-tight leading-[1.05]">
            Kampanyalar, talepler ve onaylar <span className="text-primary">tek bir doğruluk kaynağında.</span>
          </h1>
          <p className="text-zinc-400">Ajans ekibi, müşteri ekipleri ve serbest çalışanlar için güvenli, izole çalışma alanı. Acil talepler SLA sayaçlarıyla, onaylar versiyon geçmişiyle.</p>
          <div className="grid grid-cols-3 gap-3 text-sm">
            {[["SLA", "Mesai saatine göre sayaç"], ["v1 → v2", "Versiyonlu onay"], ["0", "Müşteriler arası veri sızıntısı"]].map(([a, b]) => (
              <div key={a} className="border border-white/10 rounded-lg p-3 bg-white/5">
                <p className="font-mono font-bold text-primary">{a}</p>
                <p className="text-xs text-zinc-400 mt-1">{b}</p>
              </div>
            ))}
          </div>
        </div>
        <p className="text-xs text-zinc-500 relative">Yalnızca davet edilen kullanıcılar çalışma alanlarına erişebilir.</p>
      </div>
      <div className="flex flex-col items-center justify-center p-6 gap-6">
        <div className="lg:hidden text-center">
          <p className="font-heading font-bold text-2xl">Blacklion Operations</p>
          <p className="text-xs text-muted-foreground">Yalnızca davet edilen kullanıcılar erişebilir.</p>
        </div>
        {children}
      </div>
    </div>
  );
}
