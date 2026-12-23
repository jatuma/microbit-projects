# Smoke test, ktery bezi primo na micro:bitu.
# 1) Na desce bezi main.py; pres seriovou linku (115200) poslete Ctrl-C,
#    tim se program prerusi, ale jeho funkce zustanou v pameti.
# 2) Ctrl-E (paste mode), vlozte tento soubor, Ctrl-D.
# Skript podvrhne tlacitka, logo, akcelerometr a mikrofon a projde vsechny
# rezimy. Kazdy radek musi zacinat OK, na konci DONE.
import microbit as _mb
G = globals()
_real = dict(button_a=G['button_a'], button_b=G['button_b'], accelerometer=G['accelerometer'],
             microphone=G['microphone'], logo_tap=G['logo_tap'],
             load_pet=G['load_pet'], save_pet=G['save_pet'])
class FB:
    def __init__(s, p): s.p = p
    def was_pressed(s): return s.p
    def is_pressed(s): return s.p
class FAcc:
    def __init__(s, shake, x, y, g): s.shake = shake; s.x = x; s.y = y; s.g = g; s.t = _mb.running_time()
    def get_x(s): return s.x
    def get_y(s): return s.y
    def get_z(s): return 0
    def current_gesture(s): return s.g if _mb.running_time() - s.t < 4000 else ''   # po 4 s zpet
    def get_gestures(s): return ()
    def was_gesture(s, n): return s.shake
class FMic:
    def __init__(s, loud): s.loud = loud
    def was_event(s, e): return s.loud
    def sound_level(s): return 120
def run(name, fn, n, a=False, b=False, shake=False, loud=False, x=0, y=0, g='face up', hearts=0):
    c = [0]
    def lt():
        c[0] += 1
        return c[0] > n
    G['logo_tap'] = lt
    G['load_pet'] = lambda: hearts      # ulozena srdicka se testem neprepisou
    G['save_pet'] = lambda n: None
    G['button_a'] = FB(a); G['button_b'] = FB(b)
    G['accelerometer'] = FAcc(shake, x, y, g); G['microphone'] = FMic(loud)
    t = _mb.running_time()
    try:
        fn()
        print('OK', name, _mb.running_time() - t, 'ms')
    except Exception as e:
        print('FAIL', name, repr(e))
    finally:
        quiet()
        G.update(_real)
def scroll_all():
    for t in [GREETING, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "ÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ", "0123456789 !?:.,-="] + ANSWERS:
        scroll(t, delay=1)
    for ch in "0123456789?":
        show_char(ch)
run('scroll all', scroll_all, 0)
run('vanoce idle', mode_vanoce, 30)
run('vanoce A B shake', mode_vanoce, 2, a=True, b=True, shake=True)
run('mazlicek vajicko', mode_mazlicek, 400, a=True, hearts=-1)
run('mazlicek prani', mode_mazlicek, 300)
run('mazlicek A', mode_mazlicek, 200, a=True, hearts=4)
run('mazlicek B', mode_mazlicek, 200, b=True, hearts=5)
run('mazlicek shake', mode_mazlicek, 100, shake=True, hearts=20)
run('mazlicek loud', mode_mazlicek, 100, loud=True, hearts=20)
run('mazlicek A+B', mode_mazlicek, 400, a=True, b=True, hearts=7)
run('mazlicek otoceny', mode_mazlicek, 100, g='face down')
run('vlocky game', mode_vlocky, 400, a=True, x=600)
run('nahoda', mode_nahoda, 2, a=True, b=True, shake=True)
import gc
gc.collect()
print('free', gc.mem_free())
print('DONE')
