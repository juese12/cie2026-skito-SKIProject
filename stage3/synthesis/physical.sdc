create_clock -name clk -period 10 [get_ports clock]
set data_inputs [all_inputs -no_clocks]
set_input_delay -clock clk 0.20 $data_inputs
set_input_transition 0.05 $data_inputs
set_output_delay -clock clk 0.20 [all_outputs]
set_load 5.0 [all_outputs]
