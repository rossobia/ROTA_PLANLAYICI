import streamlit as st
import requests
import json
import pandas as pd
from datetime import datetime
import sys
import os 

API_KEY = st.secrets["API_KEY"]
GH_ROTA_URL = "https://graphhopper.com/api/1/route"
GH_GEOCODE_URL = "https://graphhopper.com/api/1/geocode" 

CUSTOM_VISUAL_FILE = "logistics_route_visual.png" 

def koordinat_bul(sehir_adı):
    """Girilen şehir adına göre [boylam, enlem] koordinatlarını GraphHopper API'den çeker."""
    
    params = {
        'q': sehir_adı, 
        'locale': 'tr',
        'limit': 1,
        'key': API_KEY,
    }
    
    try:
        response = requests.get(GH_GEOCODE_URL, params=params, timeout=20)
        response.raise_for_status() 
        data = response.json()
        
        if data and data.get('hits'):
            point = data['hits'][0]['point']
            return [point['lng'], point['lat']] 
        
        return None

    except requests.exceptions.HTTPError as http_err:
        st.error(f"Geocoding hatası (HTTP {http_err.response.status_code}): Şehir adını tam girin.") 
        return None
    except Exception as e:
        st.error(f"Beklenmedik hata (Koordinat Bulma): {e}")
        return None

def rota_bilgisi_al(baslangic_koordinat, bitis_koordinat):
    """GraphHopper API'sine istek göndererek mesafe ve güzergah bilgisini alır."""
    
    params = {
        'point': [f"{baslangic_koordinat[1]},{baslangic_koordinat[0]}", f"{bitis_koordinat[1]},{bitis_koordinat[0]}"],
        'vehicle': 'car', 
        'locale': 'tr',
        'key': API_KEY,
        'instructions': True,
        'details': ['distance', 'time'] 
    }

    try:
        response = requests.get(GH_ROTA_URL, params=params, timeout=25)
        response.raise_for_status()
        return response.json()

    except requests.exceptions.HTTPError as http_err:
        st.error(f"API İsteği Hatası (HTTP {http_err.response.status_code}): Rota hesaplanamadı.")
        return None
    except requests.exceptions.Timeout:
        st.error("Rota hesaplama zaman aşımına uğradı (504). Bağlantınızı kontrol edin.")
        return None

def format_mesafe(metre):
    """
    Mesafeyi 990 metrenin üstündeyse kilometre (km), 
    altındaysa metre (m) olarak formatlar.
    """
    if metre > 990: 
        return f"{metre / 1000:.1f} km"
    else:
        return f"{int(metre)} m"

def main():
    st.set_page_config(page_title="Lojistik Rota Planlayıcı", layout="centered")
    
    col_left, col_center, col_right = st.columns([1, 8, 1])

    with col_center:
        st.markdown("<h4 style='text-align: center; white-space: nowrap;'>API ile Rota Hesaplama</h4>", unsafe_allow_html=True)
        
    st.markdown("---")
    col_vis_left, col_vis_center, col_vis_right = st.columns([1, 4, 1])
    
    with col_vis_center:
        try:
            if os.path.exists(CUSTOM_VISUAL_FILE):
                st.image(CUSTOM_VISUAL_FILE, use_container_width=True) 
        except Exception as e:
            st.warning(f"Görsel yüklenirken bir sorun oluştu: {e}")
            pass
    
    st.markdown("---") 
    
    st.warning("Kalkış ve varış noktasını giriniz (İl, İlçe, Mahalle, Cadde girebilirsiniz.)\n\nÖrnek: Nevşehir Merkez 2000 Evler Mahallesi Mustafa Paslanmaz Caddesi")

    with st.form("rota_formu"):
        col1, col2 = st.columns(2)

        with col1:
            cikis_sehir = st.text_input("Kalkış Noktası").strip()
        
        with col2:
            varis_sehir = st.text_input("Varış Noktası").strip()
        col_btn_left, col_btn_center, col_btn_right = st.columns([1, 2, 1])
        
        with col_btn_center:
            rota_hesapla_butonu = st.form_submit_button("Başlat", use_container_width=True) 

    if rota_hesapla_butonu:
        
        if not cikis_sehir or not varis_sehir:
            st.error("Lütfen Kalkış ve Varış noktalarını girin.")
            return
        try:
            with st.spinner("Koordinatlar bulunuyor ve rota hesaplanıyor..."):
                start_coords = koordinat_bul(cikis_sehir)
                end_coords = koordinat_bul(varis_sehir)

                if not start_coords:
                    st.error(f"Kalkış noktası ({cikis_sehir}) koordinatları bulunamadı.")
                    return
                if not end_coords:
                    st.error(f"Varış noktası ({varis_sehir}) koordinatları bulunamadı.")
                    return

                rota_json = rota_bilgisi_al(start_coords, end_coords)

            if rota_json and 'paths' in rota_json and rota_json['paths']:
                
                path_summary = rota_json['paths'][0]
                
                mesafe_km = path_summary['distance'] / 1000 
                süre_saat = path_summary['time'] / 3600000    
                cikis_sehir_temiz = cikis_sehir.title()
                varis_sehir_temiz = varis_sehir.title()
                
                st.success(f"✅ Rota Başarıyla Hesaplandı: {cikis_sehir_temiz} ➡️ {varis_sehir_temiz}")
                
                col_res1, col_res2 = st.columns(2)
                with col_res1:
                    st.metric("Toplam Mesafe", f"{mesafe_km:.2f} KM")
                with col_res2:
                    st.metric("Tahmini Süre", f"{süre_saat:.1f} Saat")
                    
                if 'instructions' in path_summary:
                    st.subheader("Güzergah Adımları")
                    
                    steps_df = pd.DataFrame(path_summary['instructions'])
                    gecis_df = pd.DataFrame({
                        "Güzergah": steps_df['text'].apply(lambda x: x.replace('<a href="#', '').replace('</a>', '')), 
                        "Mesafe": steps_df['distance'].apply(format_mesafe)
                    })
                    gecis_df.index = gecis_df.index + 1
                    st.dataframe(
                        gecis_df, 
                        use_container_width=True, 
                        hide_index=False, 
                        column_config={"index": st.column_config.Column(label="Adım")} 
                    )
                else:
                    st.info("Güzergah adımları detaylı olarak mevcut değil, özet gösteriliyor.")

            else:
                st.error("API rotayı hesaplayamadı. Bağlantı veya Key kısıtlaması olabilir.")

        except ValueError:
            st.error("Lütfen girişlerin doğru formatta olduğundan emin olun.")
        except IndexError:
            st.error("API yanıtından veri çekilemedi. Rota bulunamamış olabilir.")
        except Exception as e:
            st.error(f"Genel bir hata oluştu: {e}")

if __name__ == "__main__":
    main()