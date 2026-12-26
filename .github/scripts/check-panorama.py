"""Check a 32:9 SVG and the WebP panels embedded in the flat package layout."""
import base64
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET


def check_panel(value, max_edge, identify):
    data = base64.b64decode(value, validate=True)
    # librsvg silently skips images it cannot decode. Check each one separately.
    header = subprocess.check_output([*identify, '-ping', '-format', '%m %w %h\n', 'webp:-'], input=data)
    fmt, width, height = header.split()
    if fmt != b'WEBP' or not 0 < int(width) <= max_edge or not 0 < int(height) <= max_edge:
        raise ValueError('invalid WebP panel dimensions')
    subprocess.run(['dwebp', '-quiet', '-o', '/dev/null', '--', '-'], input=data, check=True)


def check(path, max_edge, identify):
    stem = path.stem.removesuffix('@32x9')
    sources = {p.name for p in path.parent.iterdir() if p.stem == stem and p.suffix in {'.webp', '.jpg', '.jpeg', '.png'} and p.is_file() and not p.is_symlink()}
    if stem == path.stem or len(sources) != 1:
        raise ValueError('expected a single same-stem still for this @32x9 variant')
    root = ET.parse(path).getroot()
    ns = '{http://www.w3.org/2000/svg}'
    width, height = (int(root.get(k, '0')) for k in ('width', 'height'))
    if root.tag != ns + 'svg' or not 0 < height < width <= max_edge or width * 9 != height * 32:
        raise ValueError('expected a 32:9 SVG within the maximum edge')
    allowed = {ns + tag for tag in ('svg', 'image', 'circle', 'clipPath', 'defs', 'g', 'linearGradient', 'mask', 'rect', 'stop')}
    for element in root.iter():
        if element.tag not in allowed:
            raise ValueError(f'not a static image element: {element.tag}')
        for key, value in element.attrib.items():
            if key.lower().startswith('on') or (key == 'style' and value != 'mask-type:alpha'):
                raise ValueError(f'unexpected attribute: {key}')
            if key.endswith('href'):
                if element.tag != ns + 'image':
                    raise ValueError('only images may have sources')
                if value.startswith('data:image/webp;base64,'):
                    check_panel(value.split(',', 1)[1], max_edge, identify)
                elif value not in sources:
                    raise ValueError('only the canonical still or embedded WebP is allowed')
            elif 'url(' in value.lower() and not re.fullmatch(r'url\(#[\w-]+\)', value):
                raise ValueError('expected an internal mask or gradient reference')
    subprocess.run(['rsvg-convert', '-w', '512', '-h', '144', str(path)], stdout=subprocess.DEVNULL, check=True)


try:
    check(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3:])
except (ValueError, ET.ParseError, subprocess.CalledProcessError) as error:
    sys.exit(f'{sys.argv[1]}: {error}')
