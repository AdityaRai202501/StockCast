// Merton jump-diffusion Monte Carlo engine.
//
// Model (daily log returns, dt = 1/252):
//   dS/S = (mu - lambda*kappa) dt + sigma dW + (exp(J) - 1) dN
//   kappa = exp(mu_j + 0.5*sigma_j^2) - 1
//   r_t = (mu - lambda*kappa - 0.5*sigma^2)*dt + sigma*sqrt(dt)*Z
//         + sum_{i=1}^{K_t} J_i
//
//   Z ~ N(0, 1), K_t ~ Poisson(lambda*dt), J_i ~ N(mu_j, sigma_j^2)
//
// With the jump compensator kappa, E[S_T] = S0 * exp(mu * T).
// In particular, when mu = 0, E[S_T] = S0.
// When lambda = 0, Poisson/jump draws are skipped so the RNG stream matches
// simulate_cli identically for the same seed.
//
// Usage:
//   ./merton_cli --s0 <price> --mu <annual_drift> --sigma <annual_vol>
//                --lambda <jumps_per_year> --mu-j <mean_log_jump>
//                --sigma-j <std_log_jump> --days <trading_days>
//                --sims <num_sims> --seed <uint32> [--final-only]

#include "../include/rng.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace {

const double TRADING_DAYS_PER_YEAR = 252.0;
const int MAX_GRAPH_POINTS = 180;

struct Options {
    double s0 = 0.0;
    double mu = 0.0;
    double sigma = 0.0;
    double lambda = 0.0;
    double mu_j = 0.0;
    double sigma_j = 0.0;
    int days = 30;
    int sims = 10000;
    std::uint32_t seed = 0;
    bool final_only = false;
    bool has_s0 = false;
    bool has_mu = false;
    bool has_sigma = false;
    bool has_lambda = false;
    bool has_mu_j = false;
    bool has_sigma_j = false;
    bool has_seed = false;
};

void print_usage() {
    std::cerr
        << "Usage: merton_cli --s0 <price> --mu <annual_drift> "
           "--sigma <annual_vol> --lambda <jumps_per_year> "
           "--mu-j <mean_log_jump> --sigma-j <std_log_jump> "
           "--days <trading_days> --sims <num_sims> --seed <uint32> "
           "[--final-only]\n";
}

bool parse_double(const std::string& text, double& value) {
    try {
        std::size_t pos = 0;
        double parsed = std::stod(text, &pos);
        if (pos != text.size() || !std::isfinite(parsed)) return false;
        value = parsed;
        return true;
    } catch (...) {
        return false;
    }
}

bool parse_int(const std::string& text, int& value) {
    try {
        std::size_t pos = 0;
        long parsed = std::stol(text, &pos);
        if (pos != text.size() || parsed < 0 ||
            parsed > static_cast<long>(2147483647L)) {
            return false;
        }
        value = static_cast<int>(parsed);
        return true;
    } catch (...) {
        return false;
    }
}

bool parse_seed(const std::string& text, std::uint32_t& value) {
    if (text.empty() || text[0] == '-') return false;
    try {
        std::size_t pos = 0;
        unsigned long long parsed = std::stoull(text, &pos);
        if (pos != text.size() || parsed > 4294967295ULL) return false;
        value = static_cast<std::uint32_t>(parsed);
        return true;
    } catch (...) {
        return false;
    }
}

bool parse_options(int argc, char** argv, Options& opt) {
    for (int i = 1; i < argc; i++) {
        std::string arg = argv[i];

        if (arg == "--help" || arg == "-h") {
            print_usage();
            std::exit(0);
        }
        if (arg == "--final-only") {
            opt.final_only = true;
            continue;
        }

        if (i + 1 >= argc) {
            std::cerr << "ERROR: missing value for " << arg << "\n";
            return false;
        }
        std::string value = argv[++i];

        if (arg == "--s0") {
            if (!parse_double(value, opt.s0)) {
                std::cerr << "ERROR: invalid --s0\n";
                return false;
            }
            opt.has_s0 = true;
        } else if (arg == "--mu") {
            if (!parse_double(value, opt.mu)) {
                std::cerr << "ERROR: invalid --mu\n";
                return false;
            }
            opt.has_mu = true;
        } else if (arg == "--sigma") {
            if (!parse_double(value, opt.sigma)) {
                std::cerr << "ERROR: invalid --sigma\n";
                return false;
            }
            opt.has_sigma = true;
        } else if (arg == "--lambda") {
            if (!parse_double(value, opt.lambda)) {
                std::cerr << "ERROR: invalid --lambda\n";
                return false;
            }
            opt.has_lambda = true;
        } else if (arg == "--mu-j") {
            if (!parse_double(value, opt.mu_j)) {
                std::cerr << "ERROR: invalid --mu-j\n";
                return false;
            }
            opt.has_mu_j = true;
        } else if (arg == "--sigma-j") {
            if (!parse_double(value, opt.sigma_j)) {
                std::cerr << "ERROR: invalid --sigma-j\n";
                return false;
            }
            opt.has_sigma_j = true;
        } else if (arg == "--days") {
            if (!parse_int(value, opt.days)) {
                std::cerr << "ERROR: invalid --days\n";
                return false;
            }
        } else if (arg == "--sims") {
            if (!parse_int(value, opt.sims)) {
                std::cerr << "ERROR: invalid --sims\n";
                return false;
            }
        } else if (arg == "--seed") {
            if (!parse_seed(value, opt.seed)) {
                std::cerr << "ERROR: invalid --seed (expected uint32)\n";
                return false;
            }
            opt.has_seed = true;
        } else {
            std::cerr << "ERROR: unknown argument " << arg << "\n";
            return false;
        }
    }

    if (!opt.has_s0 || !opt.has_mu || !opt.has_sigma || !opt.has_lambda ||
        !opt.has_mu_j || !opt.has_sigma_j || !opt.has_seed) {
        std::cerr << "ERROR: --s0, --mu, --sigma, --lambda, --mu-j, --sigma-j "
                     "and --seed are required\n";
        return false;
    }
    if (opt.s0 <= 0.0) {
        std::cerr << "ERROR: --s0 must be positive\n";
        return false;
    }
    if (opt.sigma < 0.0) {
        std::cerr << "ERROR: --sigma must be non-negative\n";
        return false;
    }
    if (opt.lambda < 0.0) {
        std::cerr << "ERROR: --lambda must be non-negative\n";
        return false;
    }
    if (opt.sigma_j < 0.0) {
        std::cerr << "ERROR: --sigma-j must be non-negative\n";
        return false;
    }
    const double kappa = std::exp(opt.mu_j + 0.5 * opt.sigma_j * opt.sigma_j) - 1.0;
    if (!std::isfinite(kappa)) {
        std::cerr << "ERROR: jump compensator kappa overflowed\n";
        return false;
    }
    if (opt.days < 1) {
        std::cerr << "ERROR: --days must be at least 1\n";
        return false;
    }
    if (opt.sims < 10) {
        std::cerr << "ERROR: --sims must be at least 10\n";
        return false;
    }
    return true;
}

double percentile(const std::vector<double>& sorted, double q) {
    if (sorted.empty()) return 0.0;
    double pos = q * (static_cast<double>(sorted.size()) - 1.0);
    std::size_t lo = static_cast<std::size_t>(std::floor(pos));
    std::size_t hi = static_cast<std::size_t>(std::ceil(pos));
    if (lo == hi) return sorted[lo];
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - static_cast<double>(lo));
}

// Day indices (0..n_days) to keep for the graph. Small horizons keep every day;
// long horizons are evenly sampled so the payload/plot stay small.
std::vector<int> pick_output_days(int n_days) {
    std::vector<int> days;
    if (n_days + 1 <= MAX_GRAPH_POINTS) {
        for (int t = 0; t <= n_days; t++) days.push_back(t);
        return days;
    }
    for (int i = 0; i < MAX_GRAPH_POINTS; i++) {
        int t = static_cast<int>(
            std::llround(static_cast<double>(i) * n_days / (MAX_GRAPH_POINTS - 1)));
        if (days.empty() || days.back() != t) days.push_back(t);
    }
    return days;
}

struct SimResult {
    std::vector<double> finals;
    std::vector<std::vector<double>> samples;  // [output_day_index][sim]
};

SimResult simulate(const Options& opt, const std::vector<int>& out_days, double kappa) {
    SimResult res;
    res.finals.resize(static_cast<std::size_t>(opt.sims));
    if (!opt.final_only) {
        res.samples.assign(out_days.size(),
                           std::vector<double>(static_cast<std::size_t>(opt.sims)));
    }

    const double dt = 1.0 / TRADING_DAYS_PER_YEAR;
    const double drift_per_step =
        (opt.mu - opt.lambda * kappa - 0.5 * opt.sigma * opt.sigma) * dt;
    const double diffusion_per_step = opt.sigma * std::sqrt(dt);
    const bool has_jumps = opt.lambda > 0.0;
    const double lambda_dt = opt.lambda * dt;
    std::poisson_distribution<int> pois_dist(has_jumps ? lambda_dt : 1.0);

    seed_rng(opt.seed);

    for (int sim = 0; sim < opt.sims; sim++) {
        double price = opt.s0;
        std::size_t next = 0;

        if (!opt.final_only && next < out_days.size() && out_days[next] == 0) {
            res.samples[next][static_cast<std::size_t>(sim)] = price;
            next++;
        }

        for (int t = 1; t <= opt.days; t++) {
            double z = rand_normal();
            double log_ret = drift_per_step + diffusion_per_step * z;
            if (has_jumps) {
                int k = pois_dist(get_rng());
                for (int j = 0; j < k; j++) {
                    log_ret += opt.mu_j + opt.sigma_j * rand_normal();
                }
            }
            price *= std::exp(log_ret);
            if (!opt.final_only && next < out_days.size() && out_days[next] == t) {
                res.samples[next][static_cast<std::size_t>(sim)] = price;
                next++;
            }
        }
        res.finals[static_cast<std::size_t>(sim)] = price;
    }
    return res;
}

void write_array(std::ostream& out, const std::vector<double>& values) {
    out << "[";
    for (std::size_t i = 0; i < values.size(); i++) {
        if (i) out << ",";
        out << values[i];
    }
    out << "]";
}

void write_int_array(std::ostream& out, const std::vector<int>& values) {
    out << "[";
    for (std::size_t i = 0; i < values.size(); i++) {
        if (i) out << ",";
        out << values[i];
    }
    out << "]";
}

}  // namespace

int main(int argc, char** argv) {
    Options opt;
    if (!parse_options(argc, argv, opt)) {
        print_usage();
        return 1;
    }

    const double kappa = std::exp(opt.mu_j + 0.5 * opt.sigma_j * opt.sigma_j) - 1.0;

    std::vector<int> out_days;
    if (!opt.final_only) out_days = pick_output_days(opt.days);

    SimResult sim = simulate(opt, out_days, kappa);

    std::vector<double> finals_sorted = sim.finals;
    std::sort(finals_sorted.begin(), finals_sorted.end());

    double sum = std::accumulate(finals_sorted.begin(), finals_sorted.end(), 0.0);
    double mean = sum / static_cast<double>(finals_sorted.size());
    double p05 = percentile(finals_sorted, 0.05);
    double p25 = percentile(finals_sorted, 0.25);
    double p50 = percentile(finals_sorted, 0.50);
    double p75 = percentile(finals_sorted, 0.75);
    double p95 = percentile(finals_sorted, 0.95);
    std::size_t tail_count = std::max<std::size_t>(
        1, static_cast<std::size_t>(
               std::llround(0.05 * static_cast<double>(finals_sorted.size()))));
    double tail_mean = std::accumulate(
                           finals_sorted.begin(),
                           finals_sorted.begin() + tail_count, 0.0) /
                       static_cast<double>(tail_count);
    double var_95 = opt.s0 - p05;
    double cvar_95 = opt.s0 - tail_mean;
    long long profit = std::count_if(
        finals_sorted.begin(), finals_sorted.end(),
        [&opt](double x) { return x > opt.s0; });

    std::vector<double> path_p05, path_p25, path_p50, path_p75, path_p95;
    if (!opt.final_only) {
        path_p05.resize(out_days.size());
        path_p25.resize(out_days.size());
        path_p50.resize(out_days.size());
        path_p75.resize(out_days.size());
        path_p95.resize(out_days.size());

        std::vector<double> column;
        for (std::size_t j = 0; j < out_days.size(); j++) {
            column = sim.samples[j];
            std::sort(column.begin(), column.end());
            path_p05[j] = percentile(column, 0.05);
            path_p25[j] = percentile(column, 0.25);
            path_p50[j] = percentile(column, 0.50);
            path_p75[j] = percentile(column, 0.75);
            path_p95[j] = percentile(column, 0.95);
        }
    }

    std::ostringstream out;
    out << std::fixed << std::setprecision(8);
    out << "{\"params\":{\"S0\":" << opt.s0
        << ",\"mu\":" << opt.mu
        << ",\"sigma\":" << opt.sigma
        << ",\"annual_vol\":" << opt.sigma
        << ",\"lambda\":" << opt.lambda
        << ",\"mu_j\":" << opt.mu_j
        << ",\"sigma_j\":" << opt.sigma_j
        << ",\"kappa\":" << kappa << "}";
    out << ",\"assumptions\":{\"model\":\"MertonJumpDiffusion\""
        << ",\"compensator\":\"kappa=exp(mu_j+0.5*sigma_j^2)-1\""
        << ",\"drift\":\"(mu-lambda*kappa-0.5*sigma^2)*dt\""
        << ",\"trading_days_per_year\":" << TRADING_DAYS_PER_YEAR
        << ",\"dt\":" << (1.0 / TRADING_DAYS_PER_YEAR)
        << ",\"seed\":" << opt.seed
        << ",\"final_only\":" << (opt.final_only ? "true" : "false") << "}";
    out << ",\"days\":" << opt.days << ",\"sims\":" << opt.sims;

    if (!opt.final_only) {
        out << ",\"forecast\":{\"days\":";
        write_int_array(out, out_days);
        out << ",\"p05\":"; write_array(out, path_p05);
        out << ",\"p25\":"; write_array(out, path_p25);
        out << ",\"p50\":"; write_array(out, path_p50);
        out << ",\"p75\":"; write_array(out, path_p75);
        out << ",\"p95\":"; write_array(out, path_p95);
        out << "}";
    }

    out << ",\"summary\":{\"mean\":" << mean
        << ",\"median\":" << p50
        << ",\"p05\":" << p05
        << ",\"p25\":" << p25
        << ",\"p50\":" << p50
        << ",\"p75\":" << p75
        << ",\"p95\":" << p95
        << ",\"worst\":" << p05
        << ",\"best\":" << p95
        << ",\"expected_gain\":" << mean - opt.s0
        << ",\"profit_probability\":" << 100.0 * static_cast<double>(profit) /
               static_cast<double>(opt.sims)
        << ",\"var_95\":" << var_95
        << ",\"cvar_95\":" << cvar_95
        << ",\"var_95_pct_of_s0\":" << 100.0 * var_95 / opt.s0
        << ",\"cvar_95_pct_of_s0\":" << 100.0 * cvar_95 / opt.s0
        << "}}";

    std::cout << out.str() << std::endl;
    return 0;
}
