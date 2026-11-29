#include "VVDot8.h"
#include "verilated.h"
#include "verilated_saif_c.h"

#include <array>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

using Vector = std::array<uint32_t, 4>;

static Vector unpack(const std::string& hex) {
  if (hex.size() != 32) {
    throw std::runtime_error("Expected a full 128-bit word");
  }
  Vector result{};
  for (size_t index = 0; index < result.size(); ++index) {
    result[index] = std::stoul(hex.substr(24 - 8 * index, 8), nullptr, 16);
  }
  return result;
}

static void print_word(std::ostream& out, const Vector& word) {
  out << std::hex << std::setfill('0');
  for (auto it = word.rbegin(); it != word.rend(); ++it) {
    out << std::setw(8) << *it;
  }
  out << std::dec;
}

int main(int argc, char** argv) {
  if (argc != 4) {
    std::cerr << "Usage: replay STIMULUS TRACE_SAIF OUTPUT_CSV\n";
    return 2;
  }
  std::ifstream fixture(argv[1]);
  std::ofstream samples(argv[3]);
  if (!fixture || !samples) {
    std::cerr << "Cannot open stimulus or results\n";
    return 2;
  }
  VerilatedContext context;
  context.traceEverOn(true);
  VVDot8 dut(&context);
  VerilatedSaifC activity;
  dut.trace(&activity, 99);

  // Fill both pipeline stages with a known zero before observing activity.
  dut.io_enable_0 = dut.io_enable_1 = 1;
  dut.io_sew16 = 0;
  for (size_t i = 0; i < 4; ++i) {
    dut.io_vs1[i] = dut.io_vs2[i] = 0;
  }
  for (int step = 0; step < 3; ++step) {
    dut.clock = 0;
    dut.eval();
    dut.clock = 1;
    dut.eval();
  }

  activity.open(argv[2]);
  samples << "cycle,enable0,enable1,sew16,output,expected\n";
  int valid, mode;
  bool previous_valid = false;
  std::string a_text, b_text, expected_text;
  Vector previous_result{};
  size_t cycles = 0, checked = 0;
  while (fixture >> valid >> mode >> a_text >> b_text >> expected_text) {
    const Vector a = unpack(a_text);
    const Vector b = unpack(b_text);
    const Vector next_result = unpack(expected_text);
    dut.clock = 0;
    dut.io_enable_0 = valid;
    dut.io_enable_1 = previous_valid;
    dut.io_sew16 = mode;
    for (size_t i = 0; i < 4; ++i) {
      dut.io_vs1[i] = a[i];
      dut.io_vs2[i] = b[i];
    }
    dut.eval();
    activity.dump(context.time());
    context.timeInc(5000);
    dut.clock = 1;
    dut.eval();
    activity.dump(context.time());
    context.timeInc(5000);

    const Vector actual{dut.io_result[0], dut.io_result[1], dut.io_result[2], dut.io_result[3]};
    samples << cycles << ',' << valid << ',' << previous_valid << ',' << mode << ',';
    print_word(samples, actual);
    samples << ',';
    if (previous_valid) {
      print_word(samples, previous_result);
      if (actual != previous_result) {
        std::cerr << "128-bit result mismatch at cycle " << cycles << '\n';
        return 1;
      }
      ++checked;
    }
    samples << '\n';
    previous_result = next_result;
    previous_valid = valid;
    ++cycles;
  }

  dut.clock = 0;
  dut.eval();
  activity.dump(context.time());
  activity.close();
  dut.final();
  if (!fixture.eof() || previous_valid || cycles == 0) {
    std::cerr << "Malformed stimulus or missing drain cycle\n";
    return 1;
  }
  std::cout << "PASS cycles=" << cycles << " exact_128bit_outputs=" << checked << '\n';
}
