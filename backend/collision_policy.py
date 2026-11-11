"""Editor character collision, separate from camera/bullet flags and edit picking.

Native ground is a positive physical-surface flag. Not being ignoreCollision is
not sufficient: many decorative native materials have no ground tag at all.
Raw properties are never changed by this preview policy or by texture assignment.
"""
import re

def tags(text):
    if not text.strip():return set()
    # Native legacy WB often contains unclosed <ignoreShade> tags. Read exact
    # opening tag tokens rather than rejecting otherwise valid collision flags.
    return set(re.findall(r'<\s*([A-Za-z][A-Za-z0-9_.:-]*)(?=[\s/>])',text))

def character_collision(material, surface='', native=True, background=False):
    if background:return False
    if not native:return True
    flags=tags(material)|tags(surface)
    return 'ground' in flags and 'ignoreCollision' not in flags
