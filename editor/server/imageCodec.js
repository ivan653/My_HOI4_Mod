import fs from 'fs';
import zlib from 'zlib';

// CRC32 table for PNG chunks
const CRC_TABLE = new Uint32Array(256);
for (let n = 0; n < 256; n++) {
  let c = n;
  for (let k = 0; k < 8; k++) {
    c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  }
  CRC_TABLE[n] = c >>> 0;
}

function crc32(buf) {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) {
    c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
  }
  return (c ^ 0xffffffff) >>> 0;
}

function pngChunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length, 0);
  const typeBuf = Buffer.from(type, 'ascii');
  const crcBuf = Buffer.alloc(4);
  crcBuf.writeUInt32BE(crc32(Buffer.concat([typeBuf, data])), 0);
  return Buffer.concat([len, typeBuf, data, crcBuf]);
}

export function encodePng(width, height, rgba) {
  const sig = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 6; // RGBA
  ihdr[10] = 0;
  ihdr[11] = 0;
  ihdr[12] = 0;

  const stride = width * 4;
  const raw = Buffer.alloc((stride + 1) * height);
  for (let y = 0; y < height; y++) {
    raw[y * (stride + 1)] = 0; // filter None
    rgba.copy(raw, y * (stride + 1) + 1, y * stride, (y + 1) * stride);
  }
  const idat = zlib.deflateSync(raw);
  return Buffer.concat([
    sig,
    pngChunk('IHDR', ihdr),
    pngChunk('IDAT', idat),
    pngChunk('IEND', Buffer.alloc(0)),
  ]);
}

export function decodeTga(buf) {
  const idLength = buf[0];
  const imageType = buf[2];
  const width = buf.readUInt16LE(12);
  const height = buf.readUInt16LE(14);
  const bpp = buf[16];
  const descriptor = buf[17];
  const topOrigin = (descriptor & 0x20) !== 0;
  const bytesPerPixel = bpp >> 3;

  let offset = 18 + idLength;
  const totalPixels = width * height;
  const rgba = Buffer.alloc(totalPixels * 4);

  const putPixel = (idx, r, g, b, a) => {
    const x = idx % width;
    const rawY = Math.floor(idx / width);
    const y = topOrigin ? rawY : height - 1 - rawY;
    const di = (y * width + x) * 4;
    rgba[di] = r;
    rgba[di + 1] = g;
    rgba[di + 2] = b;
    rgba[di + 3] = a;
  };

  if (imageType === 2) {
    for (let i = 0; i < totalPixels; i++) {
      const b = buf[offset++];
      const g = buf[offset++];
      const r = buf[offset++];
      const a = bytesPerPixel === 4 ? buf[offset++] : 255;
      putPixel(i, r, g, b, a);
    }
  } else if (imageType === 10) {
    let i = 0;
    while (i < totalPixels && offset < buf.length) {
      const header = buf[offset++];
      const count = (header & 0x7f) + 1;
      if (header & 0x80) {
        const b = buf[offset++];
        const g = buf[offset++];
        const r = buf[offset++];
        const a = bytesPerPixel === 4 ? buf[offset++] : 255;
        for (let k = 0; k < count && i < totalPixels; k++) {
          putPixel(i++, r, g, b, a);
        }
      } else {
        for (let k = 0; k < count && i < totalPixels; k++) {
          const b = buf[offset++];
          const g = buf[offset++];
          const r = buf[offset++];
          const a = bytesPerPixel === 4 ? buf[offset++] : 255;
          putPixel(i++, r, g, b, a);
        }
      }
    }
  } else {
    throw new Error(`Unsupported TGA type: ${imageType}`);
  }

  return { width, height, rgba };
}

function rgb565ToRgb888(c) {
  const r = (((c >> 11) & 0x1f) * 255 + 15) / 31;
  const g = (((c >> 5) & 0x3f) * 255 + 31) / 63;
  const b = ((c & 0x1f) * 255 + 15) / 31;
  return [r | 0, g | 0, b | 0];
}

export function decodeDds(buf) {
  if (buf.toString('ascii', 0, 4) !== 'DDS ') {
    throw new Error('Not a DDS file');
  }
  const height = buf.readUInt32LE(12);
  const width = buf.readUInt32LE(16);
  const fourCC = buf.toString('ascii', 84, 88);
  const rgbBitCount = buf.readUInt32LE(88);
  const rgba = Buffer.alloc(width * height * 4);
  let offset = 128;

  if (fourCC === 'DXT1' || fourCC === 'DXT3' || fourCC === 'DXT5') {
    const blockBytes = fourCC === 'DXT1' ? 8 : 16;
    const bw = Math.max(1, Math.ceil(width / 4));
    const bh = Math.max(1, Math.ceil(height / 4));

    for (let by = 0; by < bh; by++) {
      for (let bx = 0; bx < bw; bx++) {
        const blockStart = offset;
        offset += blockBytes;
        const colorOffset = fourCC === 'DXT1' ? blockStart : blockStart + 8;

        const c0 = buf.readUInt16LE(colorOffset);
        const c1 = buf.readUInt16LE(colorOffset + 2);
        const lut = buf.readUInt32LE(colorOffset + 4);
        const [r0, g0, b0] = rgb565ToRgb888(c0);
        const [r1, g1, b1] = rgb565ToRgb888(c1);

        const colors = [
          [r0, g0, b0, 255],
          [r1, g1, b1, 255],
          c0 > c1 || fourCC !== 'DXT1'
            ? [((2 * r0 + r1) / 3) | 0, ((2 * g0 + g1) / 3) | 0, ((2 * b0 + b1) / 3) | 0, 255]
            : [((r0 + r1) / 2) | 0, ((g0 + g1) / 2) | 0, ((b0 + b1) / 2) | 0, 255],
          c0 > c1 || fourCC !== 'DXT1'
            ? [((r0 + 2 * r1) / 3) | 0, ((g0 + 2 * g1) / 3) | 0, ((b0 + 2 * b1) / 3) | 0, 255]
            : [0, 0, 0, 0],
        ];

        // DXT5 alpha palette
        let a0 = 255, a1 = 255, alphaBits = 0n;
        if (fourCC === 'DXT5') {
          a0 = buf[blockStart];
          a1 = buf[blockStart + 1];
          alphaBits = buf.readBigUInt64LE(blockStart) >> 16n;
        }

        for (let py = 0; py < 4; py++) {
          for (let px = 0; px < 4; px++) {
            const x = bx * 4 + px;
            const y = by * 4 + py;
            if (x >= width || y >= height) continue;
            const pIdx = py * 4 + px;
            const cIdx = (lut >>> (pIdx * 2)) & 0x3;
            const col = colors[cIdx];
            let alpha = col[3];

            if (fourCC === 'DXT3') {
              const aByte = buf[blockStart + (pIdx >> 1)];
              const a4 = pIdx & 1 ? aByte >> 4 : aByte & 0x0f;
              alpha = a4 * 17;
            } else if (fourCC === 'DXT5') {
              const code = Number((alphaBits >> BigInt(pIdx * 3)) & 0x7n);
              if (code === 0) alpha = a0;
              else if (code === 1) alpha = a1;
              else if (a0 > a1) alpha = Math.round(((8 - code) * a0 + (code - 1) * a1) / 7);
              else if (code === 6) alpha = 0;
              else if (code === 7) alpha = 255;
              else alpha = Math.round(((6 - code) * a0 + (code - 1) * a1) / 5);
            }

            const di = (y * width + x) * 4;
            rgba[di] = col[0];
            rgba[di + 1] = col[1];
            rgba[di + 2] = col[2];
            rgba[di + 3] = alpha;
          }
        }
      }
    }
    return { width, height, rgba };
  }

  // Uncompressed 32-bit BGRA / 24-bit BGR
  const bpp = rgbBitCount === 24 ? 3 : 4;
  for (let i = 0; i < width * height; i++) {
    const b = buf[offset++];
    const g = buf[offset++];
    const r = buf[offset++];
    const a = bpp === 4 ? buf[offset++] : 255;
    const di = i * 4;
    rgba[di] = r;
    rgba[di + 1] = g;
    rgba[di + 2] = b;
    rgba[di + 3] = a;
  }
  return { width, height, rgba };
}

export function convertImageToPngFile(srcAbsPath, dstPngPath) {
  const ext = srcAbsPath.toLowerCase();
  const buf = fs.readFileSync(srcAbsPath);
  if (ext.endsWith('.png')) {
    fs.copyFileSync(srcAbsPath, dstPngPath);
    return;
  }
  if (ext.endsWith('.tga')) {
    const { width, height, rgba } = decodeTga(buf);
    fs.writeFileSync(dstPngPath, encodePng(width, height, rgba));
    return;
  }
  if (ext.endsWith('.dds')) {
    const { width, height, rgba } = decodeDds(buf);
    fs.writeFileSync(dstPngPath, encodePng(width, height, rgba));
    return;
  }
  throw new Error(`Unsupported image extension: ${srcAbsPath}`);
}
