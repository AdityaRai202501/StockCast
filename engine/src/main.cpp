#include "../include/rng.hpp"
#include <iostream>
#include <iomanip>
#include <fstream>
#include <sstream>
#include <vector>
#include <algorithm>
#include <numeric>
#include <cmath>

std::vector<double> load_prices(const std::string& filename) {
    std::vector<double> prices;
    std::ifstream file(filename);
    if (!file.is_open()) {
        std::cerr << "ERROR: prices.csv not found!\n";
        std::cerr << "Run: python3 fetch.py first\n";
        return prices;
    }

    std::string line;
    std::getline(file, line);
    while (std::getline(file, line)) {
        std::stringstream ss(line);
        std::string date, price;
        std::getline(ss, date,  ',');
        std::getline(ss, price, ',');
        if (!price.empty())
            prices.push_back(std::stod(price));
    }
    return prices;
}

struct Params {
    double S0;
    double mu;
    double sigma;
};

Params compute_params(const std::vector<double>& prices) {
        std::vector<double> returns;
    for (size_t i = 1; i < prices.size(); i++)
        returns.push_back(std::log(prices[i] / prices[i-1]));

    double sum = std::accumulate(returns.begin(), returns.end(), 0.0);
    double mu  = sum / returns.size();

    double sq  = 0.0;
    for (double r : returns) sq += (r - mu) * (r - mu);
    double sigma = std::sqrt(sq / returns.size());

    return {prices.back(), mu, sigma};
}

std::vector<double> simulate(Params p, int days, int n_sims) {
    std::vector<double> final_prices;
    final_prices.reserve(n_sims);

    double drift = p.mu - 0.5 * p.sigma * p.sigma;

    for (int sim = 0; sim < n_sims; sim++) {
        double price = p.S0;
        for (int t = 1; t < days; t++) {
            double Z = rand_normal();
            price   *= std::exp(drift + p.sigma * Z);
        }
        final_prices.push_back(price);
    }
    return final_prices;
}

int main() {
    std::cout << "\n===  Monte Carlo Simulator  ===\n\n";

    auto prices = load_prices("prices.csv");
    if (prices.empty()) return 1;
    std::cout << "Loaded " << prices.size() << " days of data\n";


    Params p = compute_params(prices);

    std::cout << std::fixed << std::setprecision(2);
    std::cout << "\n--- Real Market Parameters ---\n";
    std::cout << "Latest price     : Rs " << p.S0  << "\n";
    std::cout << "Daily mean       : "    << p.mu    * 100 << "%\n";
    std::cout << "Daily volatility : "    << p.sigma * 100 << "%\n";
    std::cout << "Annual volatility: "    << p.sigma * std::sqrt(252) * 100 << "%\n";

    int n_sims = 10000;
    int n_days = 252;

    std::cout << "\nRunning " << n_sims<< " simulations for " << n_days << " days...\n";

    auto results = simulate(p, n_days, n_sims);


    std::sort(results.begin(), results.end());

    double sum  = std::accumulate(results.begin(), results.end(), 0.0);
    double mean = sum / results.size();

    double worst  = results[(int)(0.05 * results.size())];
    double best   = results[(int)(0.95 * results.size())];
    double median = results[results.size() / 2];

    long long profit = std::count_if(
        results.begin(), results.end(),
        [&p](double x){ return x > p.S0; }
    );


    std::cout << "\n--- Monte Carlo Results (1 Year Forecast) ---\n";
    std::cout << "Mean price        : Rs " << mean                          << "\n";
    std::cout << "Median price      : Rs " << median                        << "\n";
    std::cout << "Worst case  (5%)  : Rs " << worst                         << "\n";
    std::cout << "Best case  (95%)  : Rs " << best                          << "\n";
    std::cout << "Expected gain/loss: Rs " << mean - p.S0                   << "\n";
    std::cout << "Profit probability: "
              << 100.0 * profit / n_sims   << "%\n";

    return 0;
}
