"""Native display transactions and persistent appearance preferences."""
import ast
import gi
import configparser
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
from backend import ROOT, atomic, run

sys.path.insert(0, str(ROOT.parent.parent / 'desktop'))
from floral_paths import CONFIG, SOURCE  # ~/.config, and the tracked folder Git runs in  # noqa: E402
PREFS = ROOT/'appearance.json'
MONITORS = CONFIG/'hypr/monitors.lua'


def monitors():
    return json.loads(run('hyprctl','monitors','all','-j'))


def monitor_specs(data):
    return [dict(output=m['name'], disabled=m.get('disabled',False),
        mode=f"{m['width']}x{m['height']}@{m['refreshRate']:.5f}" if m.get('width') else 'preferred',
        position=f"{m['x']}x{m['y']}", scale=m.get('scale',1) or 1,
        transform=m.get('transform',0), mirror='' if m.get('mirrorOf') in (None,'none','') else m['mirrorOf'],
        vrr=int(m.get('vrr',False)), bitdepth=10 if m.get('currentFormat','').endswith('2101010') else 8)
        for m in data]


def validate_displays(specs):
    enabled={s['output'] for s in specs if not s.get('disabled',False)}
    if not enabled: raise ValueError('Keep at least one display enabled.')
    names=[s['output'] for s in specs]
    if len(names)!=len(set(names)):raise ValueError('Duplicate output.')
    for s in specs:
        if s.get('disabled'):continue
        if type(s.get('scale')) not in (int,float) or not .5 <= s['scale'] <= 3:raise ValueError('Scale must be between 50% and 300%.')
        if not re.fullmatch(r'(\d+x\d+@\d+(?:\.\d+)?|preferred)',s.get('mode','')):raise ValueError('Invalid display mode.')
        if s['mode']!='preferred':
            dimensions=map(int,s['mode'].split('@')[0].split('x'))
            if any(abs(d/s['scale']-round(d/s['scale']))>.001 for d in dimensions):
                raise ValueError('This scale does not fit the selected resolution. Try 100%, 125%, 150% or 200%.')
        if not re.fullmatch(r'-?\d+x-?\d+',s.get('position','')):raise ValueError('Invalid display position.')
        if s.get('transform',0) not in range(8):raise ValueError('Invalid rotation.')
        target=s.get('mirror','')
        if target and (target not in enabled or target==s['output']):raise ValueError('Choose a different enabled display to mirror.')
        visited={s['output']}
        while target:
            if target in visited:raise ValueError('Displays cannot mirror each other in a loop.')
            visited.add(target)
            target=next(x.get('mirror','') for x in specs if x['output']==target)


def monitor_lua(specs):
    def lua(value):
        if isinstance(value,bool):return str(value).lower()
        if isinstance(value,str):return json.dumps(value,ensure_ascii=False)
        if isinstance(value,(float,int)):return str(value)
        raise ValueError('Invalid monitor value')
    keys=('output','disabled','mode','position','scale','transform','mirror','vrr','bitdepth')
    return '-- Managed by Floral Settings\n'+'\n'.join('hl.monitor({ '+', '.join(k+' = '+lua(s[k]) for k in keys if k in s)+' })' for s in specs)+'\n'


def apply_monitors(specs):
    validate_displays(specs)
    # Enable outputs before disabling others, so a laptop-only/external-only change stays visible.
    specs=sorted(specs,key=lambda s:bool(s.get('disabled')))
    result=run('hyprctl','eval',monitor_lua(specs).split('\n',1)[1])
    if 'error' in result.lower():raise RuntimeError(result)


def begin_display_preview(specs):
    validate_displays(specs)
    folder=Path(tempfile.mkdtemp(prefix='dark-floral-display-'))
    request={'before':monitor_specs(monitors()),'after':specs,'parent':os.getpid()}
    atomic(folder/'request.json',json.dumps(request))
    subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--guard',str(folder)],
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    end=time.monotonic()+12
    while time.monotonic()<end:
        if (folder/'result.json').exists():raise RuntimeError(json.loads((folder/'result.json').read_text()).get('error','Display change failed.'))
        if (folder/'ready').exists():return folder
        time.sleep(.1)
    (folder/'revert').touch()
    raise RuntimeError('Display preview did not start. Previous settings will be restored.')


def finish_display_preview(folder,keep):
    (folder/('keep' if keep else 'revert')).touch()
    end=time.monotonic()+12
    while time.monotonic()<end:
        if (folder/'result.json').exists():
            result=json.loads((folder/'result.json').read_text())
            if result.get('error'):raise RuntimeError(result['error'])
            return result['status']
        time.sleep(.1)
    raise RuntimeError('Display transaction is still finishing. Refresh the display page.')


def display_guard(folder,timeout=20):
    request=json.loads((folder/'request.json').read_text())
    try:
        apply_monitors(request['after'])
        (folder/'ready').touch()
        end=time.monotonic()+timeout
        keep=False
        while time.monotonic()<end:
            if (folder/'revert').exists():break
            try:os.kill(request['parent'],0)
            except ProcessLookupError:break
            if (folder/'keep').exists():keep=True;break
            time.sleep(.1)
        if keep:
            atomic(MONITORS,monitor_lua(request['after']))
            status='kept'
        else:
            apply_monitors(request['before']);status='reverted'
        atomic(folder/'result.json',json.dumps({'status':status}))
    except Exception as error:
        try:apply_monitors(request['before'])
        except Exception as rollback_error:
            error=RuntimeError(f'{error}; restore failed: {rollback_error}')
        atomic(folder/'result.json',json.dumps({'error':str(error)}))


def update_env(values,path=None):
    path=path or CONFIG/'uwsm/env-hyprland'
    text=path.read_text() if path.exists() else ''
    for key,value in values.items():
        if not re.fullmatch('[A-Z_]+',key):raise ValueError('Invalid environment name')
        line='export '+key+'='+shlex.quote(str(value))
        pattern=r'(?m)^export '+re.escape(key)+r'=.*$'
        if re.search(pattern,text):text=re.sub(pattern,lambda _:line,text)
        else:text+='\n'+line+'\n'
    atomic(path,text)


def wallpaper_config(path,fit):
    if fit not in ('cover','contain','fill','tile'):raise ValueError('Invalid wallpaper fit')
    if any(c in str(path) for c in '\n\r,#{}'):raise ValueError('This wallpaper filename contains unsupported configuration characters.')
    return f'# Managed by Floral Settings\nwallpaper {{\n    monitor =\n    path = {path}\n    fit_mode = {fit}\n}}\nsplash = false\nipc = true\n'


def read_ini(path):
    parser=configparser.ConfigParser(interpolation=None);parser.optionxform=str
    parser.read(path)
    if not parser.has_section('Settings'):parser.add_section('Settings')
    return parser


def write_ini(parser,path):
    import io
    out=io.StringIO();parser.write(out,space_around_delimiters=False)
    atomic(path,out.getvalue())


def installed_themes():
    themes=set();icons=set();cursors=set()
    for base in [Path('/usr/share/themes'),Path.home()/'.themes',Path.home()/'.local/share/themes']:
        if base.exists():
            themes.update(p.name for p in base.iterdir() if (p/'gtk-3.0/gtk.css').exists())
    for base in [Path('/usr/share/icons'),Path.home()/'.icons',Path.home()/'.local/share/icons']:
        if base.exists():
            for p in base.iterdir():
                if (p/'cursors').is_dir() or (p/'manifest.hl').is_file():cursors.add(p.name)
                if (p/'index.theme').exists() and p.name not in ('default','hicolor'):
                    index=configparser.ConfigParser(interpolation=None,strict=False)
                    try:
                        index.read(p/'index.theme')
                        if index.get('Icon Theme','Directories',fallback=''):icons.add(p.name)
                    except configparser.Error:pass
    return {'themes':sorted(themes),'icons':sorted(icons),'cursors':sorted(cursors)}


def current_appearance():
    ini=read_ini(CONFIG/'gtk-3.0/settings.ini')['Settings']
    def setting(key,default):
        try:return ast.literal_eval(run('gsettings','get','org.gnome.desktop.interface',key))
        except Exception:return default
    wallpaper='';fit='cover'
    text=(CONFIG/'hypr/hyprpaper.conf').read_text()
    match=re.search(r'(?m)^\s*path\s*=\s*(.+)$',text)
    if match:wallpaper=str(Path(match[1].strip()).expanduser())
    match=re.search(r'fit_mode\s*=\s*(\w+)',text)
    if match:fit=match[1]
    data={'gtk_theme':ini.get('gtk-theme-name','adw-gtk3-dark'),
        'icon_theme':ini.get('gtk-icon-theme-name','Papirus-Dark'),
        'cursor_theme':setting('cursor-theme','Adwaita'),
        'cursor_size':setting('cursor-size',24),
        'font':ini.get('gtk-font-name',setting('font-name','Noto Sans 10')),
        'wallpaper':wallpaper,'fit':fit}
    data.update(installed_themes())
    return data


def set_wallpaper(path,fit):
    path=Path(path).expanduser().resolve()
    if not path.is_file():raise ValueError('Choose an existing image file.')
    config=wallpaper_config(str(path),fit)
    outputs=json.loads(run('hyprctl','monitors','-j'))
    fallback=run('hyprctl','hyprpaper','wallpaper',f',{path},{fit}')
    if 'error' in fallback.lower():raise RuntimeError(fallback)
    for output in outputs:
        result=run('hyprctl','hyprpaper','wallpaper',f"{output['name']},{path},{fit}")
        if 'error' in result.lower():raise RuntimeError(result)
    atomic(CONFIG/'hypr/hyprpaper.conf',config)
    # Keep the existing wallpaper tool in sync if it is used elsewhere.
    path_ini=CONFIG/'waypaper/config.ini'
    if path_ini.exists():
        ini=read_ini(path_ini);ini['Settings']['wallpaper']=str(path);ini['Settings']['fill']={'cover':'fill','contain':'fit','fill':'stretch','tile':'tile'}[fit]
        write_ini(ini,path_ini)


def set_appearance(values,persist=True):
    allowed={'gtk_theme','icon_theme','cursor_theme','cursor_size','font','wallpaper','fit'}
    if set(values)-allowed:raise ValueError('Unknown appearance setting')
    for k,v in values.items():
        if k=='cursor_size':
            if type(v) is not int or not 16<=v<=64:raise ValueError('Cursor size must be 16–64.')
        elif not isinstance(v,str) or any(c in v for c in '\n\r\x00'):raise ValueError('Invalid appearance value')
    mapping={'gtk_theme':('gtk-theme-name','gtk-theme'),'icon_theme':('gtk-icon-theme-name','icon-theme'),
             'cursor_theme':('gtk-cursor-theme-name','cursor-theme'),'cursor_size':('gtk-cursor-theme-size','cursor-size'),'font':('gtk-font-name','font-name')}
    for key,(_,gkey) in mapping.items():
        if key in values:run('gsettings','set','org.gnome.desktop.interface',gkey,repr(values[key]) if isinstance(values[key],str) else str(values[key]))
    for version in ('gtk-3.0','gtk-4.0'):
        path=CONFIG/version/'settings.ini';ini=read_ini(path)
        for key,(ikey,_) in mapping.items():
            if key in values:ini['Settings'][ikey]=str(values[key])
        ini['Settings']['gtk-application-prefer-dark-theme']='1'
        write_ini(ini,path)
    env={}
    if 'gtk_theme' in values:env['GTK_THEME']=values['gtk_theme']
    if 'cursor_theme' in values:env.update(XCURSOR_THEME=values['cursor_theme'],HYPRCURSOR_THEME=values['cursor_theme'])
    if 'cursor_size' in values:env.update(XCURSOR_SIZE=values['cursor_size'],HYPRCURSOR_SIZE=values['cursor_size'])
    if env:
        update_env(env)
        run('systemctl','--user','set-environment',*(f'{k}={v}' for k,v in env.items()))
        run('dbus-update-activation-environment',*(f'{k}={v}' for k,v in env.items()))
        run('hyprctl','eval','; '.join('hl.env('+json.dumps(k)+', '+json.dumps(str(v))+')' for k,v in env.items()))
        os.environ.update({k:str(v) for k,v in env.items()})
    if 'cursor_theme' in values or 'cursor_size' in values:
        current=current_appearance()
        run('hyprctl','setcursor',values.get('cursor_theme',current['cursor_theme']),str(values.get('cursor_size',current['cursor_size'])))
    if 'wallpaper' in values or 'fit' in values:
        current=current_appearance();set_wallpaper(values.get('wallpaper',current['wallpaper']),values.get('fit',current['fit']))
    if persist:
        old=json.loads(PREFS.read_text()) if PREFS.exists() else {}
        theme=(CONFIG/'themes/.current').read_text().strip()
        if old.get('theme')!=theme:old={}
        old.update(values);old['theme']=theme
        atomic(PREFS,json.dumps(old,indent=2)+'\n')
        # The Adaptive theme repaints the whole desktop from the new wallpaper (lock screen
        # included); any other theme only regenerates the lock screen, which shows it too.
        if 'wallpaper' in values and theme=='adaptive':repaint_adaptive()
        elif 'wallpaper' in values or 'fit' in values:refresh_lock()


FACE=Path.home()/'.face'


def avatar():
    return str(FACE) if FACE.is_file() else ''


def set_avatar(source):
    """Save a centered square 512px PNG of `source` as ~/.face and show it on the lock screen.

    ~/.face.icon points at it for login screens that read that name (SDDM, given access to your home)."""
    gi.require_version('GdkPixbuf','2.0')
    from gi.repository import GdkPixbuf
    info,width,height=GdkPixbuf.Pixbuf.get_file_info(str(source))
    if not info:raise ValueError('Choose an image file.')
    scale=512/min(width,height)
    image=GdkPixbuf.Pixbuf.new_from_file_at_scale(str(source),max(512,round(width*scale)),max(512,round(height*scale)),False)
    image=image.new_subpixbuf((image.get_width()-512)//2,(image.get_height()-512)//2,512,512)
    temporary=FACE.with_name('.face.floral-new')
    image.savev(str(temporary),'png',[],[])
    temporary.chmod(0o644)
    temporary.replace(FACE)
    icon=FACE.with_name('.face.icon')
    if not icon.exists() and not icon.is_symlink():icon.symlink_to('.face')
    refresh_lock()


def remove_avatar():
    icon=FACE.with_name('.face.icon')
    if icon.is_symlink() and os.readlink(icon)=='.face':icon.unlink()
    FACE.unlink(missing_ok=True)
    refresh_lock()


def refresh_lock():
    """Regenerate design/hyprlock.conf; hyprlock reads it each time the screen locks."""
    subprocess.run(['/usr/bin/python',str(CONFIG/'design/apply.py'),'--no-reload'],check=True,capture_output=True,timeout=120)


def repaint_adaptive():
    """Re-apply the Adaptive theme in the background: it takes its colors from the wallpaper just saved."""
    subprocess.Popen([sys.executable,str(CONFIG/'themes/theme-switch'),'adaptive'],stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)


def restore_appearance(theme):
    if PREFS.exists():
        values=json.loads(PREFS.read_text())
        if values.pop('theme',None)==theme:set_appearance(values,persist=False)

if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--guard':
    display_guard(Path(sys.argv[2]))
