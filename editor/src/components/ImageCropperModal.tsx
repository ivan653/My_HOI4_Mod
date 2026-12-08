import React, { useEffect, useRef, useState } from 'react';
import {
  X,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Maximize,
  Minimize,
  Check,
  Download,
  Move,
} from 'lucide-react';

export interface CropTargetSpec {
  kind: 'flag' | 'portrait_large' | 'portrait_small';
  title: string;
  targetWidth: number;
  targetHeight: number;
}

export const CROP_SPECS: Record<CropTargetSpec['kind'], CropTargetSpec> = {
  flag: {
    kind: 'flag',
    title: 'Редактор прапора (82×52 + 41×26 + 10×7 .tga)',
    targetWidth: 82,
    targetHeight: 52,
  },
  portrait_large: {
    kind: 'portrait_large',
    title: 'Редактор портрету лідера/генерала (156×210 .tga)',
    targetWidth: 156,
    targetHeight: 210,
  },
  portrait_small: {
    kind: 'portrait_small',
    title: 'Редактор іконки радника (65×67 .tga)',
    targetWidth: 65,
    targetHeight: 67,
  },
};

interface ImageCropperModalProps {
  open: boolean;
  fileUrl: string | null;
  spec: CropTargetSpec;
  onClose: () => void;
  onConfirm: (croppedPngDataUrl: string) => Promise<void> | void;
}

export const ImageCropperModal: React.FC<ImageCropperModalProps> = ({
  open,
  fileUrl,
  spec,
  onClose,
  onConfirm,
}) => {
  const [img, setImg] = useState<HTMLImageElement | null>(null);
  const [scale, setScale] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [bgColor, setBgColor] = useState<'transparent' | '#0f172a' | '#000000'>('transparent');
  const [saving, setSaving] = useState(false);

  const dragRef = useRef<{ sx: number; sy: number; ox: number; oy: number } | null>(null);
  const previewCanvasRef = useRef<HTMLCanvasElement | null>(null);

  // Viewport size in UI pixels (scaled up so it's comfortable to edit)
  const uiScale = spec.targetWidth < 100 ? 4 : 2;
  const viewW = spec.targetWidth * uiScale;
  const viewH = spec.targetHeight * uiScale;

  const fitCover = (loaded: HTMLImageElement, mode: 'cover' | 'contain') => {
    const sx = viewW / loaded.width;
    const sy = viewH / loaded.height;
    const s = mode === 'cover' ? Math.max(sx, sy) : Math.min(sx, sy);
    setScale(Number(s.toFixed(3)));
    setOffset({ x: 0, y: 0 });
  };

  useEffect(() => {
    if (!open || !fileUrl) return;
    const image = new Image();
    image.onload = () => {
      setImg(image);
      fitCover(image, 'cover');
    };
    image.src = fileUrl;
  }, [open, fileUrl, spec.targetWidth, spec.targetHeight]);

  // Redraw preview canvas whenever transform changes
  useEffect(() => {
    const canvas = previewCanvasRef.current;
    if (!canvas || !img) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, viewW, viewH);
    if (bgColor !== 'transparent') {
      ctx.fillStyle = bgColor;
      ctx.fillRect(0, 0, viewW, viewH);
    }

    const drawW = img.width * scale;
    const drawH = img.height * scale;
    const dx = viewW / 2 - drawW / 2 + offset.x;
    const dy = viewH / 2 - drawH / 2 + offset.y;

    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(img, dx, dy, drawW, drawH);
  }, [img, scale, offset, bgColor, viewW, viewH]);

  if (!open || !fileUrl) return null;

  const renderTargetDataUrl = (mime: 'image/png' | 'image/jpeg' = 'image/png'): string => {
    const out = document.createElement('canvas');
    out.width = spec.targetWidth;
    out.height = spec.targetHeight;
    const ctx = out.getContext('2d')!;
    if (mime === 'image/jpeg' || bgColor !== 'transparent') {
      ctx.fillStyle = bgColor === 'transparent' ? '#000000' : bgColor;
      ctx.fillRect(0, 0, out.width, out.height);
    }
    if (img) {
      const ratio = spec.targetWidth / viewW;
      const drawW = img.width * scale * ratio;
      const drawH = img.height * scale * ratio;
      const dx = out.width / 2 - drawW / 2 + offset.x * ratio;
      const dy = out.height / 2 - drawH / 2 + offset.y * ratio;
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(img, dx, dy, drawW, drawH);
    }
    return out.toDataURL(mime, 0.95);
  };

  const downloadConverted = (mime: 'image/png' | 'image/jpeg') => {
    const url = renderTargetDataUrl(mime);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${spec.kind}_${spec.targetWidth}x${spec.targetHeight}.${mime === 'image/png' ? 'png' : 'jpg'}`;
    a.click();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-xs">
      <div className="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
          <div>
            <h3 className="text-sm font-bold text-white">{spec.title}</h3>
            <p className="text-[11px] text-slate-400">
              Перетягуйте зображення мишею, змінюйте масштаб коліщатком або повзунком
            </p>
          </div>
          <button onClick={onClose} className="rounded p-1 text-slate-400 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Interactive Crop Area */}
        <div className="flex flex-1 flex-col items-center justify-center gap-4 overflow-y-auto bg-slate-950/90 p-5">
          <div className="relative flex items-center justify-center rounded-xl border border-slate-800 bg-[radial-gradient(#1e293b_1px,transparent_1px)] [background-size:12px_12px] p-4">
            <div
              onMouseDown={(e) => {
                dragRef.current = { sx: e.clientX, sy: e.clientY, ox: offset.x, oy: offset.y };
              }}
              onMouseMove={(e) => {
                if (!dragRef.current) return;
                setOffset({
                  x: dragRef.current.ox + (e.clientX - dragRef.current.sx),
                  y: dragRef.current.oy + (e.clientY - dragRef.current.sy),
                });
              }}
              onMouseUp={() => (dragRef.current = null)}
              onMouseLeave={() => (dragRef.current = null)}
              onWheel={(e) => {
                e.preventDefault();
                setScale((s) => {
                  const next = s * (e.deltaY < 0 ? 1.08 : 0.92);
                  return Number(Math.min(5, Math.max(0.1, next)).toFixed(3));
                });
              }}
              style={{ width: viewW, height: viewH }}
              className="relative cursor-move overflow-hidden rounded-md border-2 border-amber-400 shadow-2xl"
            >
              <canvas ref={previewCanvasRef} width={viewW} height={viewH} className="block" />
              {/* Rule-of-thirds subtle guide */}
              <div className="pointer-events-none absolute inset-0 border border-white/10">
                <div className="absolute left-1/3 top-0 h-full w-px bg-white/10" />
                <div className="absolute left-2/3 top-0 h-full w-px bg-white/10" />
                <div className="absolute left-0 top-1/3 h-px w-full bg-white/10" />
                <div className="absolute left-0 top-2/3 h-px w-full bg-white/10" />
              </div>
              <div className="pointer-events-none absolute bottom-1.5 right-1.5 flex items-center gap-1 rounded bg-black/60 px-1.5 py-0.5 text-[10px] text-amber-200">
                <Move className="h-3 w-3" /> {spec.targetWidth}×{spec.targetHeight}
              </div>
            </div>
          </div>

          {/* Controls */}
          <div className="w-full max-w-lg space-y-3 rounded-xl border border-slate-800 bg-slate-900/80 p-3.5">
            <div className="flex items-center gap-3">
              <ZoomOut className="h-4 w-4 shrink-0 text-slate-400" />
              <input
                type="range"
                min={0.1}
                max={4}
                step={0.02}
                value={scale}
                onChange={(e) => setScale(Number(e.target.value))}
                className="flex-1 accent-amber-500"
              />
              <ZoomIn className="h-4 w-4 shrink-0 text-slate-400" />
              <span className="w-14 text-right font-mono text-xs text-amber-300">
                {Math.round(scale * 100)}%
              </span>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() => img && fitCover(img, 'cover')}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                >
                  <Maximize className="h-3 w-3" /> Заповнити
                </button>
                <button
                  type="button"
                  onClick={() => img && fitCover(img, 'contain')}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                >
                  <Minimize className="h-3 w-3" /> Вписати
                </button>
                <button
                  type="button"
                  onClick={() => img && fitCover(img, 'cover')}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                >
                  <RotateCcw className="h-3 w-3" /> Скинути
                </button>
              </div>

              <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
                Фон:
                {(
                  [
                    ['transparent', 'Прозор.'],
                    ['#0f172a', 'Темний'],
                    ['#000000', 'Чорний'],
                  ] as const
                ).map(([val, lbl]) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => setBgColor(val)}
                    className={`rounded px-2 py-0.5 text-[10px] ${
                      bgColor === val
                        ? 'bg-amber-500 text-slate-950 font-semibold'
                        : 'bg-slate-800 text-slate-300'
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* Footer Actions */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 bg-slate-900 px-4 py-3">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => downloadConverted('image/png')}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
            >
              <Download className="h-3.5 w-3.5" /> Скачати PNG
            </button>
            <button
              type="button"
              onClick={() => downloadConverted('image/jpeg')}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
            >
              <Download className="h-3.5 w-3.5" /> Скачати JPG
            </button>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              Скасувати
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={async () => {
                setSaving(true);
                try {
                  const dataUrl = renderTargetDataUrl('image/png');
                  await onConfirm(dataUrl);
                  onClose();
                } finally {
                  setSaving(false);
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              <Check className="h-4 w-4" />
              {saving ? 'Конвертація у .tga...' : 'Застосувати та зберегти в мод (.tga)'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
