#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace dust_error {
struct Point { double concentration; double mass_g; };
struct Bin { const char* name; double fraction; double amplitude; double exponent; double slope; double threshold_g; std::vector<Point> points; };
inline double invert(const std::vector<Point>& p, double c) {
  if (c <= 0 || p.empty()) return 0;
  if (c <= p.front().concentration) return c*p.front().mass_g/p.front().concentration;
  if (c > p.back().concentration) throw std::out_of_range("concentration exceeds a bin calibration range");
  for (std::size_t i=1;i<p.size();++i) if(c<=p[i].concentration) {
    const auto& a=p[i-1]; const auto& b=p[i];
    const double t=(c-a.concentration)/(b.concentration-a.concentration);
    return a.mass_g+t*(b.mass_g-a.mass_g);
  }
  return p.back().mass_g;
}
inline double delta(const Bin& b, double m) {
  return b.amplitude > 0 ? b.amplitude*std::pow(m,b.exponent) : b.slope*std::max(0.0,m-b.threshold_g);
}
inline const std::vector<Bin>& bins() {
  static const std::vector<Bin> v = {
    {"<20", 0.296819855067, 0.00144680071074, 2.25, 0, 0, {{36.3636363636, 2.5712}, {127.636849132, 10.1162}, {218.531375167, 15.1911}, {301.411031702, 19.7152}, {372.712003101, 24.6324}, {523.422649341, 33.8759}}},
    {"20-45", 0.427598905348, 0, 0, 0.121236809017, 5.70785, {{45.9279038718, 3.3952}, {105.740987984, 8.0205}, {146.862483311, 11.4148}, {185.847797063, 14.4303}, {230.173564753, 17.3697}, {303.871829105, 23.2211}, {411.748998665, 30.6087}, {471.028037383, 34.9715}, {560.213618158, 40.2269}, {728.971962617, 52.1677}}},
    {"45-60", 0.145846678166, 0, 0, 0.128320830443, 2.02185, {{42.7236315087, 4.0437}, {62.4833110814, 6.348}, {93.4579439252, 8.9523}, {145.794392523, 13.2826}, {181.575433912, 15.8609}, {204.539385848, 18.5262}, {280.90787717, 23.2159}, {297.463284379, 26.7422}}},
    {"60-90", 0.109636496687, 0, 0, 0.13896847792, 4.3103, {{24.0320427236, 3.0162}, {43.7917222964, 5.6044}, {79.5727636849, 9.561}, {113.217623498, 13.3365}, {143.658210948, 16.9952}, {148.464619493, 18.9081}, {170.894526035, 20.9178}, {201.335113485, 24.4084}, {224.299065421, 27.7397}, {278.2376502, 31.6547}}},
    {"90-125", 0.0187496862596, 0, 0, 0.105590006385, 5.12555, {{28.3044058745, 3.8694}, {35.7810413885, 6.3817}, {42.7236315087, 8.1972}, {53.9385847797, 9.4704}, {81.7089452603, 14.9341}, {97.7303070761, 17.1151}, {118.558077437, 20.5561}, {139.919893191, 25.6236}}},
    {"125-150", 0.00120462460835, 0, 0, 0.111065803873, 9.05955, {{14.953271028, 3.8404}, {28.8384512684, 6.9744}, {46.4619492657, 11.1447}, {71.562082777, 15.3389}, {85.4472630174, 18.6721}, {97.7303070761, 20.3074}, {106.809078772, 21.9622}, {135.113484646, 26.2471}, {162.349799733, 34.3291}, {191.188251001, 39.5363}}},
    {"150-180", 0.000136573845075, 0, 0, 0.0986784825546, 2.72435, {{15.4873164219, 5.4487}, {22.4299065421, 7.9089}, {33.1108144192, 11.1015}, {37.917222964, 13.9946}, {56.0747663551, 17.1943}, {74.2323097463, 25.276}}},
    {"180-212", 6.97267578605e-06, 0, 0, 0, 0, {}},
    {"212-250", 2.05350721781e-07, 0, 0, 0.130587237085, 14.19855, {{3.20427236315, 3.1453}, {4.80640854473, 6.9876}, {7.47663551402, 13.0598}, {8.01068090788, 11.8229}, {9.61281708945, 15.3373}, {11.214953271, 18.3786}, {17.6234979973, 21.8004}, {20.8277703605, 24.4497}, {30.9746328438, 28.6179}}},
  }; return v;
}
inline double predict_bias_m(double concentration_mg_m3, double true_distance_m) {
  if (concentration_mg_m3 < 0 || true_distance_m < 0) throw std::invalid_argument("inputs must be nonnegative");
  double correction_mm=0;
  for (const auto& b : bins()) correction_mm += delta(b, invert(b.points, concentration_mg_m3*b.fraction));
  return -(correction_mm/1000.0)*(true_distance_m/8.149);
}
inline double measured_distance_m(double concentration_mg_m3, double true_distance_m) {
  return true_distance_m + predict_bias_m(concentration_mg_m3,true_distance_m);
}
} // namespace dust_error
