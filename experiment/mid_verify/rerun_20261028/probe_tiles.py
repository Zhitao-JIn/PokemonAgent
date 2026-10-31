from pathlib import Path
import sys,json
root=Path.cwd();sys.path.insert(0,str(root))
from pyboy import PyBoy
from pokemon_agent.world.screen_text import read_screen_text,read_tiles
from pokemon_agent.world.ram import W_TILEMAP
p=root/'evals/agent_short_goal_run/dataset/v20261021_retest5/states/knowledge_catch_weaken_target.state'
e=PyBoy(str(root/'assets/rom'),window='null',sound_emulated=False)
try:
 with p.open('rb') as f:e.load_state(f)
 e.tick(1);m=e.memory;m[0xD16D]=12;m[0xD015]=0;m[0xD016]=12
 def dump(tag):
  t=read_screen_text(m); a=read_tiles(m);print(json.dumps({'tag':tag,'screen':t.screen,'rows':[[f'{x:02X}' for x in a[r]] for r in [9,10]],'hp':[m[0xD16D],m[0xD015],m[0xD016]]},ensure_ascii=False))
 dump('set12')
 e.button('a',delay=10)
 for _ in range(300):e.tick(1)
 dump('fightmenu')
 e.button('b',delay=10)
 for _ in range(300):e.tick(1)
 dump('back')
finally:e.stop(save=False)
