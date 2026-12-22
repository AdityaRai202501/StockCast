#pragma once
#include <cstdint>
#include <random>
inline std::mt19937& get_rng() {
    static thread_local std::mt19937 rng(std::random_device{}());
    return rng;
}
inline void seed_rng(std::uint32_t seed) {
    get_rng().seed(seed);
}
inline double rand_uniform(double lo, double hi) {
    std::uniform_real_distribution<double> dist(lo, hi);
    return dist(get_rng());
}
inline double rand_normal(double mean = 0.0, double stddev = 1.0) {
    std::normal_distribution<double> dist(mean, stddev);
    return dist(get_rng());
}
