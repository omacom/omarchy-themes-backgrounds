"""Check the static artwork and layout settings shipped next to a theme's stills."""
from pathlib import Path
import re
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET


def check_names(directory):
    originals = set()
    variants = []
    for image in directory.iterdir():
        if image.name.startswith('.') or image.suffix.lower() not in {'.jpg', '.jpeg', '.png', '.webp', '.svg'}:
            continue
        if not image.is_file() or image.is_symlink():
            continue
        stem, separator, label = image.stem.partition('@')
        if separator:
            if not label or '@' in label:
                raise ValueError(f'invalid variant name: {image.name}')
            variants.append((stem, image.name))
        elif stem in originals:
            raise ValueError(f'duplicate background stem: {stem}')
        else:
            originals.add(stem)
    for stem, name in variants:
        if stem not in originals:
            raise ValueError(f'no original for variant: {name}')
    return originals


def check_settings(path):
    stems = check_names(path.parent)
    settings = tomllib.loads(path.read_text())
    if not settings:
        raise ValueError('empty layout')
    choices = {'fill': {'crop', 'fit', 'center', 'tile'}, 'backdrop': {'solid', 'edge', 'blur'}, 'svg_layout': {'responsive'}}
    for name, fields in settings.items():
        if name != 'defaults' and name not in stems:
            raise ValueError(f'no background named {name}')
        if not isinstance(fields, dict) or not fields:
            raise ValueError(f'expected settings in [{name}]')
        for key, value in fields.items():
            if isinstance(value, str):
                if key == 'focal' and len(value.split()) == 2 and all(0 <= float(n) <= 1 for n in value.split()):
                    continue
                if key == 'fill_color' and re.fullmatch(r'#[0-9a-fA-F]{6}|[a-z][a-z0-9_]*', value):
                    continue
                if value in choices.get(key, ()):
                    continue
            raise ValueError(f'invalid {key} in [{name}]: {value!r}')


def check_vector(path, max_edge):
    root = ET.parse(path).getroot()
    ns = '{http://www.w3.org/2000/svg}'
    if root.tag != ns + 'svg' or not all(0 < int(root.get(k, '0')) <= max_edge for k in ('width', 'height')):
        raise ValueError('expected a sized SVG within the maximum edge')
    shapes = {ns + tag for tag in ('svg', 'defs', 'g', 'path', 'linearGradient', 'stop', 'rect')}
    for element in root.iter():
        if element.tag not in shapes:
            raise ValueError(f'not a self-contained vector shape: {element.tag}')
        for key, value in element.attrib.items():
            if key.lower().startswith('on') or key.endswith('href') or key == 'style':
                raise ValueError(f'unexpected attribute: {key}')
            if 'url(' in value.lower() and not re.fullmatch(r'url\(#[\w-]+\)', value):
                raise ValueError('expected an internal paint reference')
    subprocess.run(['rsvg-convert', '-w', '512', '-h', '288', str(path)], stdout=subprocess.DEVNULL, check=True)


path = Path(sys.argv[1])
try:
    if sys.argv[1] == '--names':
        # Check variants even in themes without a layout file. A selected
        # file may depend on an original outside the requested subset.
        for path in sorted({Path(name).parent for name in sys.argv[2:]}):
            check_names(path)
    elif path.name == 'backgrounds.toml':
        check_settings(path)
    else:
        check_vector(path, int(sys.argv[2]))
except (ValueError, ET.ParseError, subprocess.CalledProcessError) as error:
    sys.exit(f'{path}: {error}')
