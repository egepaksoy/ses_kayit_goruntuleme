# Ses Kayıtları Filtreleme Uygulaması

Bu proje, birden fazla JSON metadata dosyasını okuyup tek bir görünüm altında filtrelemeyi sağlar.

Öne çıkan özellikler:
- birden fazla klasörden JSON yükleme
- seçili JSON dosyalarının eklenmesi
- cihaz, kayıt eden, konum, mikrofon, etiket, anomali ve arama bazlı filtreleme
- tablo görünümü ve seçili kaydın detay paneli
- ses dosyalarının bulunduğu klasörlerin gösterimi
- Windows Explorer üzerinden klasör açma

## Kurulum

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

## Çalıştırma

```bash
streamlit run app.py
```

## Kullanım

1. JSON klasör yolunu yazın veya birden fazla klasör satır satır ekleyin.
2. İsterseniz JSON dosyalarını doğrudan seçerek ekleyin.
3. "Klasörü yükle / yenile" butonuna basın.
4. Tablodaki kayıtlardan biri seçildiğinde detay görünümü otomatik güncellenir.
5. Filtreleri uygulayıp/temizleyip uygun kayıtları listeleyebilirsiniz.

## Yapı

- `app.py` : Streamlit arayüzü ve veri işleme mantığı
- `requirements.txt` : Python bağımlılıkları
- `demo_data/` : örnek metadata dosyaları
- `.gitignore` : GitHub için gereksiz dosyaları dışarıda tutar

## Örnek filtreler

- cihaz: `kahve_makinesi`
- kayıt eden: `Ege Paksoy`
- konum: `Ofis`
- mikrofon: `Kulaklık`
- etiket: `test`
