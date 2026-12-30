// @fastcheck function: clamp
// @fastcheck args: x:int, lo:int, hi:int
// @fastcheck requires: lo <= hi
// @fastcheck ensures: lo <= result && result <= hi

int clamp(int x, int lo, int hi) {
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
}
