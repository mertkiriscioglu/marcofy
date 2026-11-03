# Müşteri Silme

Agency Admin'in bir müşteriyi ve o müşteriye ait tüm verileri Blacklion Operations'tan kalıcı olarak silmesini sağlar.
Silme işlemi geri alınamaz. Kazara silmeyi önlemek için güçlü bir onay adımı vardır.

## Kimler için
- **Agency Admin:** müşteriyi silebilen tek rol.
- **Account Manager, Designer/Specialist, Freelancer:** silme butonunu görmez, silme yapamaz.
- **Müşteri kullanıcıları (Client Admin / Client User):** silinen müşterinin portalına erişimleri hemen kapanır.

## Temel özellikler ve deneyim
- Müşteriler listesinde ve müşteri detayında yalnızca Agency Admin'e görünen bir **"Müşteriyi sil"** butonu.
- Onay penceresinde silinecek her şeyin özeti gösterilir: proje, görev, kampanya, içerik, onay talebi, acil talep ve dosya sayıları.
- Butonun açılması için müşteri adının tam olarak yazılması gerekir.
- Silmeyle birlikte o müşteriye ait her şey kalıcı olarak kaldırılır:
  - projeler, görevler ve alt görevler
  - yorumlar ve ekler
  - kampanyalar, pazarlama planları ve sosyal medya içerikleri
  - yüklenen kreatif dosyaları
  - onay talepleri ve acil talepler
  - müşteriyle ilgili bildirimler ve rapor anlık görüntüleri
- Müşteri kullanıcılarının bu müşteriye üyeliği silinir; bir sonraki istekte erişimleri kesilir.
  - Kişinin başka bir ajans veya müşteride üyeliği varsa o üyelik etkilenmez.
- Denetim kaydında yalnızca şu bilgi kalır: hangi müşterinin, kim tarafından, ne zaman silindiği ve kaç kaydın kaldırıldığı. İçerik saklanmaz.
- Raporlar silinen müşteri olmadan yeniden hesaplanır.
- Bir ajans yalnızca kendi müşterisini silebilir; başka bir ajansın müşterisine yönelik istek reddedilir.

## Kullanıcı akışı
1. Agency Admin Müşteriler sayfasında müşterinin satırındaki menüden veya müşteri detayından "Müşteriyi sil"e tıklar.
2. Silinecek verilerin özeti ve "Bu işlem geri alınamaz" uyarısı gösterilir.
3. Admin müşteri adını yazar; "Kalıcı olarak sil" butonu aktifleşir.
4. Silme tamamlanınca "Müşteri silindi" bildirimi çıkar ve liste güncellenir.
5. O müşterinin portalında açık oturumu olan kullanıcı "Bu çalışma alanına erişiminiz yok" ekranına düşer.

## Arayüz hissi
- Mevcut tasarım dili korunur.
- Silme butonu kırmızı ve sade tutulur; sayfada öne çıkmaz.
- Onay penceresi, okunması kolay sayılar içeren net ve sakin bir uyarı ekranıdır.
- Tüm metinler Türkçedir.

## Uygulama aşamaları
**Aşama 1 (şimdi yapılacak – MVP)**
- Agency Admin'e özel kalıcı silme: özet, isim yazarak onay, bağlı tüm verilerin ve dosyaların silinmesi.
- Müşteri kullanıcılarının erişiminin hemen kapanması.
- Silmenin denetim kaydına yazılması.
- Ajanslar arası izolasyonun korunması.

**Aşama 2 (sonra)**
- Silmeden önce müşterinin tüm verilerinin bir dosya olarak indirilebilmesi.

**Aşama 3 (sonra)**
- Silme yerine geçici "pasife alma" seçeneği: müşteri listeden gizlenir, veriler kalır.

## Varsayımlar
- Siz kalıcı silmeyi seçtiniz. Bu nedenle PRD'deki "iş kayıtlarında soft delete" kuralı müşteri silmede uygulanmaz. Denetim kaydında yalnızca silme olayının özeti kalır.
- Onay için müşteri adının yazılması yeterli sayılır; ayrıca şifre istenmez.
- [DEMO] müşteriler de aynı şekilde silinebilir.
- Platform Super Admin, bu ajansta Agency Admin rolüne sahip olduğu için silebilir. Platform yetkisi tek başına başka bir ajansın müşterisini silme hakkı vermez.
- Silmede e-posta gönderilmez. Yalnızca silen admin uygulama içinde bildirim alır.
- Görevlerde atanmış ajans çalışanlarının hesapları ve ajans üyelikleri silinmez.
