from flask import Blueprint, jsonify, current_app, request
import requests

weather_bp = Blueprint('weather', __name__)

ICON_MAP = {
    'Thunderstorm': '⛈️', 'Drizzle': '🌦️', 'Rain': '🌧️',
    'Snow': '❄️', 'Clear': '☀️', 'Clouds': '☁️',
    'Mist': '🌫️', 'Fog': '🌫️', 'Haze': '🌫️',
    'Dust': '🌪️', 'Sand': '🌪️', 'Smoke': '🌫️',
    'Tornado': '🌪️', 'Squall': '🌬️',
}


def _c(k):
    """Kelvin → Celsius."""
    return round(k - 273.15, 1)


def get_weather_data(lat=None, lon=None, city=None):
    api_key = current_app.config['OPENWEATHER_API_KEY']
    if not api_key:
        return _mock_weather()

    try:
        # ─── Current ──────────────────────────────────────────────────────────
        base = 'https://api.openweathermap.org/data/2.5'
        params = {'appid': api_key, 'lang': 'pt_br'}

        if lat and lon:
            params.update({'lat': lat, 'lon': lon})
        else:
            params['q'] = city or current_app.config['DEFAULT_CITY']

        r = requests.get(f'{base}/weather', params=params, timeout=6)
        r.raise_for_status()
        data = r.json()

        # ─── Forecast (próximas horas) ────────────────────────────────────────
        f_params = dict(params)
        f_params['cnt'] = 5
        fr = requests.get(f'{base}/forecast', params=f_params, timeout=6)
        fr.raise_for_status()
        forecast_data = fr.json()

        main_weather = data['weather'][0]['main']
        forecast = []
        for item in forecast_data.get('list', [])[:5]:
            forecast.append({
                'time': item['dt_txt'][11:16],
                'temp': _c(item['main']['temp']),
                'icon': ICON_MAP.get(item['weather'][0]['main'], '🌡️'),
                'desc': item['weather'][0]['description'],
            })

        return {
            'city':        data['name'],
            'country':     data['sys']['country'],
            'temp':        _c(data['main']['temp']),
            'feels_like':  _c(data['main']['feels_like']),
            'temp_min':    _c(data['main']['temp_min']),
            'temp_max':    _c(data['main']['temp_max']),
            'humidity':    data['main']['humidity'],
            'wind':        round(data['wind']['speed'] * 3.6, 1),  # m/s → km/h
            'description': data['weather'][0]['description'].capitalize(),
            'icon':        ICON_MAP.get(main_weather, '🌡️'),
            'main':        main_weather,
            'visibility':  data.get('visibility', 0) // 1000,  # m → km
            'forecast':    forecast,
        }
    except Exception as e:
        print(f'[NOVA] Weather fetch error: {e}')
        return _mock_weather()


def _mock_weather():
    return {
        'city': 'São Paulo', 'country': 'BR',
        'temp': 22.5, 'feels_like': 21.0,
        'temp_min': 18.0, 'temp_max': 27.0,
        'humidity': 72, 'wind': 12.4,
        'description': 'Parcialmente nublado', 'icon': '⛅',
        'main': 'Clouds', 'visibility': 10,
        'forecast': [
            {'time': '15:00', 'temp': 24.0, 'icon': '⛅',  'desc': 'Nublado'},
            {'time': '18:00', 'temp': 21.0, 'icon': '🌧️', 'desc': 'Chuva leve'},
            {'time': '21:00', 'temp': 18.5, 'icon': '🌧️', 'desc': 'Chuva'},
            {'time': '00:00', 'temp': 17.0, 'icon': '☁️',  'desc': 'Nublado'},
            {'time': '03:00', 'temp': 16.0, 'icon': '☁️',  'desc': 'Nublado'},
        ],
        'mock': True,
    }


@weather_bp.route('/weather')
def weather():
    lat  = request.args.get('lat')
    lon  = request.args.get('lon')
    city = request.args.get('city')
    return jsonify(get_weather_data(lat=lat, lon=lon, city=city))