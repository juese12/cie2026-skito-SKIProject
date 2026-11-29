#include "VVimacMeasured.h"
#include "verilated.h"
#include "verilated_saif_c.h"

#include <array>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <random>
#include <string>

using Vector = std::array<uint32_t, 4>;

static Vector multiply_low(const Vector& a, const Vector& b, unsigned mode) {
  const unsigned width = 8U << mode;
  Vector result{};
  if (width == 64) {
    for (unsigned word = 0; word < 4; word += 2) {
      const uint64_t left = a[word] | (uint64_t(a[word + 1]) << 32);
      const uint64_t right = b[word] | (uint64_t(b[word + 1]) << 32);
      const uint64_t product = left * right;
      result[word] = uint32_t(product);
      result[word + 1] = uint32_t(product >> 32);
    }
  } else {
    const uint32_t mask = uint32_t((uint64_t(1) << width) - 1);
    for (unsigned word = 0; word < 4; ++word) {
      for (unsigned bit = 0; bit < 32; bit += width) {
        const uint32_t left = (a[word] >> bit) & mask;
        const uint32_t right = (b[word] >> bit) & mask;
        result[word] |= ((left * right) & mask) << bit;
      }
    }
  }
  return result;
}

static void hex_word(std::ostream& stream, const Vector& value) {
  stream << std::hex << std::setfill('0');
  for (auto word = value.rbegin(); word != value.rend(); ++word) {
    stream << std::setw(8) << *word;
  }
  stream << std::dec;
}

int main(int argc, char** argv) {
  if (argc != 4) {
    std::cerr << "Usage: replay [stream|burst|idle] TRACE_SAIF OUTPUT_CSV\n";
    return 2;
  }
  const std::string workload(argv[1]);
  std::ofstream samples(argv[3]);
  if (!samples || (workload != "stream" && workload != "burst" && workload != "idle")) {
    return 2;
  }

  VerilatedContext context;
  context.traceEverOn(true);
  VVimacMeasured dut(&context);
  VerilatedSaifC activity;
  dut.trace(&activity, 99);
  constexpr unsigned stimulus_cycles = 256;
  constexpr unsigned cycles = stimulus_cycles + 1;
  constexpr unsigned vmul = 0x060;
  std::mt19937 rng(2026);
  Vector expected{};
  bool previous_valid = false;
  unsigned previous_mode = 0;
  unsigned previous_tag = 0;

  auto drive = [&](bool valid, unsigned mode, const Vector& a, const Vector& b) {
    dut.io_in_valid = valid;
    dut.io_in_bits_ctrl_fuOpType = vmul;
    dut.io_in_bits_ctrl_vpu_vsew = mode;
    dut.io_in_bits_ctrl_vpu_vuopIdx = 0;
    dut.io_in_bits_ctrlPipe_1_fuOpType = vmul;
    dut.io_in_bits_ctrlPipe_2_fuOpType = vmul;
    dut.io_in_bits_ctrlPipe_2_robIdx_flag = 0;
    dut.io_in_bits_ctrlPipe_2_robIdx_value = previous_tag;
    dut.io_in_bits_ctrlPipe_2_pdest = previous_tag;
    dut.io_in_bits_ctrlPipe_2_vecWen = previous_valid;
    dut.io_in_bits_ctrlPipe_2_v0Wen = 0;
    dut.io_in_bits_ctrlPipe_2_vpu_vill = 0;
    dut.io_in_bits_ctrlPipe_2_vpu_vma = 0;
    dut.io_in_bits_ctrlPipe_2_vpu_vta = 0;
    dut.io_in_bits_ctrlPipe_2_vpu_vsew = previous_mode;
    dut.io_in_bits_ctrlPipe_2_vpu_vlmul = 0;
    dut.io_in_bits_ctrlPipe_2_vpu_vm = 1;
    dut.io_in_bits_ctrlPipe_2_vpu_vstart = 0;
    dut.io_in_bits_ctrlPipe_2_vpu_vuopIdx = 0;
    dut.io_in_bits_validPipe_0 = valid;
    dut.io_in_bits_validPipe_1 = previous_valid;
    dut.io_in_bits_validPipe_2 = previous_valid;
    dut.io_in_bits_dataPipe_2_src_4 = 16U >> previous_mode;
    for (unsigned word = 0; word < 4; ++word) {
      dut.io_in_bits_data_src_0[word] = a[word];
      dut.io_in_bits_data_src_1[word] = b[word];
      dut.io_in_bits_data_src_2[word] = 0;
      dut.io_in_bits_dataPipe_2_src_2[word] = 0;
      dut.io_in_bits_dataPipe_2_src_3[word] = 0;
    }
    dut.io_out_ready = 1;
    dut.io_vxrm = 0;
  };

  // Settle both stages with known full-width zero multiplies outside the window.
  dut.reset = 1;
  for (unsigned phase = 0; phase < 5; ++phase) {
    dut.clock = 0;
    drive(phase > 0 && phase < 4, 0, {}, {});
    dut.eval();
    dut.clock = 1;
    dut.eval();
    dut.reset = 0;
    previous_valid = phase > 0 && phase < 4;
  }

  activity.open(argv[2]);
  samples << "cycle,in_valid,in_sew,out_valid,rob,pdest,result\n";
  unsigned checked = 0;
  for (unsigned cycle = 0; cycle < cycles; ++cycle) {
    const bool in_window = cycle < stimulus_cycles;
    const bool valid = in_window && (workload == "stream" || (workload == "burst" && cycle % 4 < 2));
    const unsigned mode = valid ? (workload == "stream" ? cycle % 4 : (cycle / 4 + cycle % 4) % 4) : 0;
    Vector a{}, b{};
    if (valid) {
      for (unsigned word = 0; word < 4; ++word) {
        a[word] = rng();
        b[word] = rng();
      }
    }
    dut.clock = 0;
    drive(valid, mode, a, b);
    dut.eval();
    activity.dump(context.time());
    context.timeInc(5000);
    dut.clock = 1;
    dut.eval();
    activity.dump(context.time());
    context.timeInc(5000);

    const bool out_valid = dut.io_out_valid;
    const Vector actual{dut.io_out_bits_res_data[0], dut.io_out_bits_res_data[1],
                        dut.io_out_bits_res_data[2], dut.io_out_bits_res_data[3]};
    if (!dut.io_in_ready || out_valid != previous_valid ||
        (out_valid && (actual != expected || !dut.io_out_bits_ctrl_vecWen ||
                       dut.io_out_bits_ctrl_robIdx_value != previous_tag ||
                       dut.io_out_bits_ctrl_pdest != previous_tag || dut.io_out_bits_res_vxsat ||
                       dut.io_out_bits_ctrl_exceptionVec_2))) {
      std::cerr << "Ordinary multiply check failed in " << workload << " at cycle " << cycle << '\n';
      return 1;
    }
    samples << cycle << ',' << valid << ',' << (8U << mode) << ',' << out_valid << ',';
    if (out_valid) {
      samples << unsigned(dut.io_out_bits_ctrl_robIdx_value) << ','
              << unsigned(dut.io_out_bits_ctrl_pdest) << ',';
      hex_word(samples, actual);
      ++checked;
    } else {
      samples << ",,";
    }
    samples << '\n';
    expected = multiply_low(a, b, mode);
    previous_valid = valid;
    previous_mode = mode;
    previous_tag = valid ? (cycle & 255U) : 0;
  }
  dut.clock = 0;
  dut.eval();
  activity.dump(context.time());
  activity.close();
  dut.final();
  std::cout << "PASS cycles=" << cycles << " exact_128bit_outputs=" << checked << '\n';
}
