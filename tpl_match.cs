using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Text;

// .NET Framework 4.x. Coordinates in the output are relative to the supplied ROI.
static class TemplateMatch
{
    const double Threshold = 0.90;
    const int MaxPixels = 16777216;

    sealed class ImageData
    {
        public readonly int Width, Height;
        public readonly int[] Pixels;

        public ImageData(string file)
        {
            using (var bitmap = new Bitmap(file)) {
                Width = bitmap.Width;
                Height = bitmap.Height;
                if ((long)Width * Height > MaxPixels) throw new ArgumentException();
                Pixels = new int[Width * Height];
                var area = new Rectangle(0, 0, Width, Height);
                var data = bitmap.LockBits(area, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
                try {
                    var row = new byte[Width * 4];
                    for (int y = 0; y < Height; ++y) {
                        Marshal.Copy(IntPtr.Add(data.Scan0, y * data.Stride), row, 0, row.Length);
                        for (int x = 0; x < Width; ++x) {
                            int i = x * 4;
                            // Integer luminance in thousandths; uniform pixels have exactly zero variance.
                            Pixels[y * Width + x] = 299 * row[i+2] + 587 * row[i+1] + 114 * row[i];
                        }
                    }
                }
                finally { bitmap.UnlockBits(data); }
            }
        }
    }

    sealed class Integral
    {
        readonly long[] sums, squares;
        public readonly int Stride;
        public Integral(ImageData image)
        {
            Stride = image.Width + 1;
            sums = new long[Stride * (image.Height + 1)];
            squares = new long[sums.Length];
            for (int y = 0; y < image.Height; ++y) {
                long row = 0, row2 = 0;
                for (int x = 0; x < image.Width; ++x) {
                    long v = image.Pixels[y * image.Width + x];
                    row += v;
                    row2 += v * v;
                    int i = (y + 1) * Stride + x + 1;
                    sums[i] = sums[i-Stride] + row;
                    squares[i] = squares[i-Stride] + row2;
                }
            }
        }

        public long Sum(int p, int width, int rows)
        {
            return sums[p+rows+width] - sums[p+rows] - sums[p+width] + sums[p];
        }

        public long SumSquares(int p, int width, int rows)
        {
            return squares[p+rows+width] - squares[p+rows] - squares[p+width] + squares[p];
        }
    }

    // For a large template, bound the full NCC by the dot product of block means
    // plus Cauchy-Schwarz on the two residuals. This is a rejection filter only.
    struct Block
    {
        public int Offset, Width, Rows, Area;
        public double Mean;
    }

    static Block[] Partition(ImageData t, int stride, double mean, out double residual)
    {
        residual = 0;
        if (t.Width < 12 || t.Height < 12) return null;
        var blocks = new List<Block>();
        for (int y = 0; y < 4; ++y) {
            for (int x = 0; x < 4; ++x) {
                int x0 = x*t.Width/4, x1 = (x+1)*t.Width/4;
                int y0 = y*t.Height/4, y1 = (y+1)*t.Height/4;
                long sum = 0;
                for (int j = y0; j < y1; ++j)
                    for (int i = x0; i < x1; ++i) sum += t.Pixels[j*t.Width+i];
                int area = (x1-x0)*(y1-y0);
                double avg = (double)sum / area;
                for (int j = y0; j < y1; ++j)
                    for (int i = x0; i < x1; ++i) {
                        double d = t.Pixels[j*t.Width+i] - avg;
                        residual += d*d;
                    }
                blocks.Add(new Block { Offset=y0*stride+x0, Width=x1-x0,
                    Rows=(y1-y0)*stride, Area=area, Mean=avg-mean });
            }
        }
        return blocks.ToArray();
    }

    static bool CanReach(Integral table, int p, Block[] blocks, double mean, double variance,
                         double residual, double cutoff)
    {
        double dot = 0, energy = 0;
        foreach (var b in blocks) {
            double total = table.Sum(p+b.Offset, b.Width, b.Rows) - b.Area * mean;
            dot += total * b.Mean;
            energy += total * total / b.Area;
        }
        double upper = dot + Math.Sqrt(Math.Max(0, variance - energy) * residual);
        return upper + Math.Abs(cutoff)*1e-8 >= cutoff;
    }

    // Adjacent translations of a single icon often all pass the gate. Only merge
    // connected pixels near the strongest peak. A distant plateau also fails closed.
    static int CountRegions(bool[] mask, int width, int best, int rx, int ry)
    {
        int count = 0;
        var todo = new Queue<int>();
        int bx = best % width, by = best / width, height = mask.Length / width;
        for (int index = -1; index < mask.Length; ++index) {
            int start = index < 0 ? best : index;
            if (!mask[start]) continue;
            count++;
            todo.Enqueue(start);
            mask[start] = false;
            while (todo.Count > 0) {
                int at = todo.Dequeue(), x = at % width, y = at / width;
                for (int j = Math.Max(0,y-1); j <= Math.Min(height-1,y+1); ++j) {
                    for (int i = Math.Max(0,x-1); i <= Math.Min(width-1,x+1); ++i) {
                        int next = j*width+i;
                        if (!mask[next]) continue;
                        if (count == 1 && (Math.Abs(i-bx) > rx || Math.Abs(j-by) > ry)) continue;
                        mask[next] = false;
                        todo.Enqueue(next);
                    }
                }
            }
        }
        return count;
    }

    static void Match(ImageData image, ImageData template)
    {
        int w = template.Width, h = template.Height, n = w*h;
        int cols = image.Width-w+1, rows = image.Height-h+1;
        if (cols <= 0 || rows <= 0) { Fail("invalid_template"); return; }

        long sum = 0;
        foreach (int v in template.Pixels) sum += v;
        double mean = (double)sum / n, variance = 0;
        foreach (int v in template.Pixels) {
            double d = v - mean;
            variance += d*d;
        }
        if (variance <= 0) { Fail("invalid_template"); return; }

        var table = new Integral(image);
        double residual;
        var blocks = Partition(template, table.Stride, mean, out residual);
        var mask = new bool[cols * rows];
        double best = -2;
        int bestIndex = 0;
        for (int y = 0; y < rows; ++y) {
            for (int x = 0; x < cols; ++x) {
                int p = y*table.Stride + x;
                long patchSum = table.Sum(p, w, h*table.Stride);
                long patchSquares = table.SumSquares(p, w, h*table.Stride);
                double patchMean = (double)patchSum / n;
                double patchVariance = patchSquares - patchSum * patchMean;
                if (patchVariance <= 0) continue;
                double norm = Math.Sqrt(variance * patchVariance);
                if (blocks != null && best > 0 &&
                    !CanReach(table, p, blocks, patchMean, patchVariance, residual,
                              Math.Min(Threshold, best)*norm)) continue;

                long dot = 0;
                for (int j = 0; j < h; ++j) {
                    int a = (y+j)*image.Width+x, b = j*w;
                    for (int i = 0; i < w; ++i)
                        dot += (long)image.Pixels[a+i] * template.Pixels[b+i];
                }
                double score = Math.Max(-1, Math.Min(1, (dot - patchSum * mean) / norm));
                int index = y*cols+x;
                if (score > best) { best = score; bestIndex = index; }
                if (score >= Threshold) mask[index] = true;
            }
        }
        if (best < Threshold) { Fail("below_threshold", best < -1 ? 0 : best); return; }
        int count = CountRegions(mask, cols, bestIndex, w/4, h/4);
        if (count != 1) { Fail("ambiguous", best, count); return; }

        int bx = bestIndex % cols, by = bestIndex / cols;
        Console.WriteLine("{{\"ok\":true,\"score\":{0:R},\"x\":{1},\"y\":{2},\"cx\":{3},\"cy\":{4},\"count\":1}}",
                          best, bx, by, bx+w/2, by+h/2);
    }

    static void Fail(string error, double score = 0, int count = 0)
    {
        Console.WriteLine("{{\"ok\":false,\"error\":\"{0}\",\"score\":{1:R},\"count\":{2}}}",
                          error, score, count);
    }

    static void Main(string[] args)
    {
        CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
        Console.OutputEncoding = new UTF8Encoding(false);
        if (args.Length != 2) { Fail("invalid_image"); return; }
        ImageData image, template;
        try { image = new ImageData(args[0]); }
        catch (Exception) { Fail("invalid_image"); return; }
        try { template = new ImageData(args[1]); }
        catch (Exception) { Fail("invalid_template"); return; }
        try { Match(image, template); }
        catch (Exception) { Fail("invalid_image"); }
    }
}
