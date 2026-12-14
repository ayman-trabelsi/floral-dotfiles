"""Static settings index: searching never reads devices or applies preferences."""
import re
import unicodedata

# Page, displayed control title, additional words people might search for.
ITEMS = (
    ('Wi-Fi & network', 'Wi-Fi', 'wifi wireless internet network radio connections'),
    ('Wi-Fi & network', 'Nearby networks', 'scan wifi ssid connection'),
    ('Wi-Fi & network', 'Bluetooth devices', 'headphones pair'),
    ('Wi-Fi & network', 'Saved connections', 'ethernet vpn password profiles'),
    ('Bluetooth', 'Bluetooth', 'adapter power wireless'),
    ('Bluetooth', 'Visible to nearby devices', 'discoverable visibility'),
    ('Bluetooth', 'Find devices', 'scan pair headphones mouse keyboard'),
    ('Sound', 'Output volume', 'speaker speakers headphones audio loudness'),
    ('Sound', 'Mute output', 'speaker silence audio'),
    ('Sound', 'Mute microphone', 'mic input privacy audio'),
    ('Sound', 'Devices and app volume', 'mixer input output audio applications'),
    ('Displays', 'Display enabled', 'monitor screen enable disable'),
    ('Displays', 'Resolution', 'monitor screen pixels size'),
    ('Displays', 'Refresh rate', 'monitor hz frequency'),
    ('Displays', 'Scale', 'monitor screen zoom hidpi'),
    ('Displays', 'Rotation', 'monitor orientation portrait'),
    ('Displays', 'Position', 'monitor arrangement coordinates'),
    ('Displays', 'Place beside another display', 'monitor arrangement extend'),
    ('Displays', 'Display mode', 'mirror extend monitor'),
    ('Displays', 'Apply layout', 'preview save monitor'),
    ('Keyboard & mouse', 'Keyboard layout', 'language xkb azerty qwerty input'),
    ('Desktop widgets', 'Desktop widgets', 'desktop clock widgets wallpaper peek super d'),
    ('Desktop widgets', 'Clock and date', 'desktop big time date widget'),
    ('Desktop widgets', 'Now playing', 'music song player cover cava visualiser widget'),
    ('Desktop widgets', 'System rings', 'cpu memory battery usage widget'),
    ('Desktop widgets', 'Note', 'quote text sticky widget'),
    ('Desktop widgets', 'Desktop menu', 'right click context menu desktop wallpaper'),
    ('Desktop widgets', 'Move widgets', 'edit arrange drag position widgets'),
    ('Top bar', 'Bar layout', 'waybar style look solid pill minimal workstation sidebar islands'),
    ('Top bar', 'Bar gallery', 'waybar layouts previews pick'),
    ('Top bar', 'Bar edge', 'waybar position top bottom left right side vertical panel move'),
    ('Top bar', 'Gap from the edge', 'waybar margin floating flush gap'),
    ('Top bar', 'Bar screens', 'waybar monitor output projector second screen'),
    ('Language & region', 'Keyboard layouts', 'azerty qwerty xkb localectl vconsole keymap install'),
    ('Language & region', 'Language', 'locale lang translation localectl region country'),
    ('Language & region', 'Time zone', 'timezone timedatectl clock hour region city'),
    ('Language & region', 'Clock', '12 24 hour am pm time format top bar lock'),
    ('Language & region', 'Home folder names', 'xdg user dirs downloads documents folders language'),
    ('Keyboard & mouse', 'Repeat delay', 'key hold typing'),
    ('Keyboard & mouse', 'Repeat rate', 'key hold typing speed'),
    ('Keyboard & mouse', 'Keyboard shortcuts', 'keybindings bindings hotkeys'),
    ('Keys', 'Add shortcut', 'keybind hotkey new command launch app shortcut'),
    ('Keys', 'Reset all shortcuts', 'keybind hotkey default restore undo'),
    ('Keys', 'Cheat sheet', 'keybind hotkey list all shortcuts super slash'),
    ('Keys', 'Open a terminal', 'keybind hotkey shortcut kitty change rebind'),
    ('Keys', 'Close window', 'keybind hotkey shortcut kill quit change rebind'),
    ('Keys', 'Lock the screen', 'keybind hotkey shortcut hyprlock change rebind'),
    ('Keys', 'Screenshot of an area', 'keybind hotkey shortcut print hyprshot change rebind'),
    ('Keyboard & mouse', 'Pointer sensitivity', 'mouse touchpad speed'),
    ('Keyboard & mouse', 'Pointer acceleration', 'mouse flat adaptive accel gaming'),
    ('Keyboard & mouse', 'Natural scrolling', 'touchpad direction reverse'),
    ('Keyboard & mouse', 'Tap to click', 'touchpad tap'),
    ('Keyboard & mouse', 'Disable touchpad while typing', 'palm rejection touchpad'),
    ('Power & battery', 'Screen brightness', 'backlight display'),
    ('Power & battery', 'Night light', 'warm screen temperature blue light'),
    ('Power & battery', 'Night light warmth', 'kelvin temperature warmer orange'),
    ('Power & battery', 'Stay awake', 'idle sleep suspend lid caffeine'),
    ('Power & battery', 'Battery', 'charge level percentage'),
    ('Power & battery', 'Battery saver', 'blur animations effects battery life eco'),
    ('Power & battery', 'Power mode', 'power saver balanced performance profile'),
    ('Power & battery', 'Gaming mode', 'games game performance fps blur animations gaps idle'),
    ('Power & battery', 'Idle schedule', 'lock dim sleep suspend timeout hypridle'),
    ('Power & battery', 'Lock on battery', 'idle lock timeout screen off dim minutes'),
    ('Power & battery', 'Lock when plugged in', 'idle lock timeout screen off minutes ac charger'),
    ('Power & battery', 'Session and power', 'lock logout suspend restart shutdown'),
    ('Appearance', 'Theme', 'colors palette dark floral matte black sportcar hearth theme-switch'),
    ('Appearance', 'Desktop image', 'wallpaper background image picture'),
    ('Appearance', 'Image fit', 'wallpaper background cover contain stretch'),
    ('Appearance', 'Save wallpaper', 'apply background image'),
    ('Appearance', 'Lock screen picture', 'avatar user photo profile face hyprlock account image'),
    ('Appearance', 'Application theme', 'gtk dark toolkit application colors'),
    ('Appearance', 'Icon theme', 'icons applications'),
    ('Appearance', 'Cursor theme', 'pointer mouse'),
    ('Appearance', 'Cursor size', 'pointer mouse'),
    ('Appearance', 'Application font', 'text typography'),
    ('Appearance', 'Make your own theme', 'create custom new theme palette colors maker wizard export import'),
    ('Appearance', 'Text size', 'font scale bigger larger smaller accessibility readability'),
    ('Appearance', 'Save appearance', 'apply theme'),
    ('Windows & workspaces', 'Animations', 'motion transitions workspace desktop'),
    ('Windows & workspaces', 'Workspace switch', 'motion slide fade vertical animation'),
    ('Windows & workspaces', 'Opening windows', 'motion pop slide fade animation open close'),
    ('Windows & workspaces', 'Background blur', 'effects translucent'),
    ('Windows & workspaces', 'Window shadows', 'effects drop shadow'),
    ('Windows & workspaces', 'Inactive window opacity', 'transparency unfocused dim'),
    ('Windows & workspaces', 'Tiling layout', 'dwindle master tiling'),
    ('Windows & workspaces', 'Inner gaps', 'window spacing tiles'),
    ('Windows & workspaces', 'Outer gaps', 'window spacing layout'),
    ('Windows & workspaces', 'Border width', 'window outline thickness'),
    ('Windows & workspaces', 'Corner rounding', 'window radius corners'),
    ('Windows & workspaces', 'Focus follows mouse', 'hover focus pointer'),
    ('Notifications', 'Do not disturb', 'dnd silence popups'),
    ('Notifications', 'Notification history', 'messages alerts calendar'),
    ('Notifications', 'Popup duration', 'timeout seconds notification'),
    ('Notifications', 'Group notifications', 'stack grouping'),
    ('Apps & startup', 'Web browser', 'default links firefox chromium'),
    ('Apps & startup', 'File manager', 'default folders files'),
    ('Apps & startup', 'Text editor', 'default text files'),
    ('Apps & startup', 'Image viewer', 'default photos pictures'),
    ('Apps & startup', 'Video player', 'default movies media'),
    ('Apps & startup', 'PDF viewer', 'default documents'),
    ('Apps & startup', 'Clipboard history', 'cliphist service background'),
    ('Apps & startup', 'Network tray icon', 'nm-applet tray service'),
    ('Apps & startup', 'Low battery alerts', 'battery warning service'),
    ('Apps & startup', 'Dock', 'nwg-dock service'),
    ('Apps & startup', 'Startup applications', 'autostart login'),
    ('Security', 'Active SSH connections', 'connected devices phone termius remote sessions clients addresses'),
    ('Security', 'SSH login notifications', 'alerts popup successful failed login attempts ssh'),
    ('Security', 'Firewall', 'ufw blocked traffic protection securite sécurité'),
    ('Security', 'SSH access', 'remote login server'),
    ('Security', 'SSH attack protection', 'fail2ban intrusion attacks attempts bans failed authentication'),
    ('Security', 'Set up Fail2ban', 'install protection detection security'),
    ('About & updates', 'Device', 'hostname computer name system information'),
    ('About & updates', 'Operating system', 'arch linux version kernel'),
    ('About & updates', 'Hyprland', 'compositor version'),
    ('About & updates', 'Dotfiles version', 'git commit floral'),
    ('About & updates', 'Desktop health', 'doctor diagnostics problems'),
    ('About & updates', 'Check for updates', 'upgrade pacman yay floral update'),
    ('About & updates', 'Recovery points', 'timeshift snapshot backup restore'),
)


def words(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    return re.findall(r'\w+', text)


def find_settings(query):
    terms = words(query)
    if not terms:
        return []
    results = []
    for page, title, aliases in ITEMS:
        haystack = ' '.join(words(f'{page} {title} {aliases}'))
        if all(term in haystack for term in terms):
            # Prefer exact titles and prefixes; otherwise preserve page/control order.
            normalized_title = ' '.join(words(title))
            normalized_query = ' '.join(terms)
            rank = 0 if normalized_title == normalized_query else (1 if normalized_title.startswith(normalized_query) else 2)
            results.append((rank, page, title))
    results.sort(key=lambda item: item[0])
    return [(page, title) for _, page, title in results]
