"""Turns raw 1-bit Playdate frames into a GIF: gif.py FRAMES OUT.gif"""
import struct
import sys

WIDTH, HEIGHT, STRIDE = 400, 240, 52
DELAY = 7  # hundredths of a second; every other frame at 30 fps


def lzw(pixels):
    """GIF's LZW with 2-bit minimum codes, which is the least the format allows."""
    clear, end = 4, 5
    out, acc, bits = bytearray(), 0, 0
    table, size = {}, 3
    next_code = 6

    def emit(code):
        nonlocal acc, bits
        acc |= code << bits
        bits += size
        while bits >= 8:
            out.append(acc & 255)
            acc >>= 8
            bits -= 8

    emit(clear)
    current = pixels[0]
    for p in pixels[1:]:
        key = (current, p)
        if key in table:
            current = table[key]
            continue
        emit(current)
        if next_code < 4096:
            table[key] = next_code
            if next_code == 1 << size and size < 12:
                size += 1
            next_code += 1
        else:
            emit(clear)
            table, size, next_code = {}, 3, 6
        current = p
    emit(current)
    emit(end)
    if bits:
        out.append(acc & 255)
    return bytes(out)


raw = open(sys.argv[1], "rb").read()
frame = STRIDE * HEIGHT
gif = bytearray(b"GIF89a" + struct.pack("<HHBBB", WIDTH, HEIGHT, 0x80, 0, 0))
gif += bytes([0x31, 0x2F, 0x28, 0xB1, 0xAE, 0xA7])  # the Playdate screen's two greys
gif += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
for at in range(0, len(raw) - frame + 1, frame):
    pixels = bytearray()
    for y in range(HEIGHT):
        row = raw[at + y * STRIDE : at + y * STRIDE + WIDTH // 8]
        pixels += bytes(b >> (7 - i) & 1 for b in row for i in range(8))
    data = lzw(pixels)
    gif += b"\x21\xf9\x04\x04" + struct.pack("<H", DELAY) + b"\x00\x00"
    gif += b"\x2c" + struct.pack("<HHHHB", 0, 0, WIDTH, HEIGHT, 0) + b"\x02"
    for i in range(0, len(data), 255):
        block = data[i : i + 255]
        gif += bytes([len(block)]) + block
    gif += b"\x00"
gif += b"\x3b"
open(sys.argv[2], "wb").write(gif)
