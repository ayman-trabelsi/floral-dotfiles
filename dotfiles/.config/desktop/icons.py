"""One icon map for the whole desktop: the bar, the OSD, quick settings and widgets.

Every glyph is a Material Design icon from the Nerd Font the design uses
(design.json icon_font), so the same state looks the same everywhere.
"""

VOLUME = {'high': '\U000f057e', 'mid': '\U000f0580', 'low': '\U000f057f', 'muted': '\U000f075f'}
HEADPHONES = {'on': '\U000f02cb', 'muted': '\U000f07ce'}
BRIGHTNESS = {'high': '\U000f00e0', 'mid': '\U000f00dd', 'low': '\U000f00de'}
MIC = {'on': '\U000f036c', 'muted': '\U000f036d'}
NIGHT = {'on': '\U000f0594', 'off': '\U000f05a8'}
# Wi-Fi from no signal to full, as Waybar's network module picks them by strength.
WIFI = ['\U000f092f', '\U000f091f', '\U000f0922', '\U000f0925', '\U000f0928']
WIFI_OFF = '\U000f092e'
ETHERNET = '\U000f0200'
# Battery from empty to full, then charging and full on the charger.
BATTERY = ['\U000f007a', '\U000f007b', '\U000f007c', '\U000f007d', '\U000f007e',
           '\U000f007f', '\U000f0081', '\U000f0082', '\U000f0079']
CHARGING = '\U000f0084'
PLUGGED = '\U000f0085'
# Weather for the desktop widget, by WMO weather code group (see weather()).
WEATHER = {
    'clear': '\U000f0599', 'clear-night': '\U000f0594',
    'partly': '\U000f0595', 'partly-night': '\U000f0f31',
    'cloudy': '\U000f0590', 'fog': '\U000f0591', 'drizzle': '\U000f0597',
    'rain': '\U000f0596', 'snow': '\U000f0598', 'storm': '\U000f067e',
}
# Words in a sink's name that mean the sound goes to your ears, not a speaker.
HEADPHONE_WORDS = ('headphone', 'headset', 'earbud', 'buds', 'airpods', 'hands-free', 'handsfree')


def level(value):
    """high, mid or low for a 0-100 value."""
    return 'high' if value > 66 else 'mid' if value > 33 else 'low'


def headphones(name):
    """True when a device name sounds like headphones or a headset."""
    name = (name or '').lower()
    return any(word in name for word in HEADPHONE_WORDS)


def volume(value, muted=False, device=''):
    """The volume icon: headphones for a headset, else the speaker at its level."""
    if headphones(device):
        return HEADPHONES['muted' if muted else 'on']
    return VOLUME['muted' if muted else level(value)]


def wifi(strength):
    """The Wi-Fi icon for a 0-100 signal strength."""
    strength = max(0, min(100, int(strength)))
    return WIFI[min(len(WIFI) - 1, strength * len(WIFI) // 100)]


def weather(kind, day=True):
    """The weather icon for a kind from widget_state.WEATHER_CODES; the moon at night."""
    if not day and kind in ('clear', 'partly'):
        kind += '-night'
    return WEATHER.get(kind, WEATHER['cloudy'])
