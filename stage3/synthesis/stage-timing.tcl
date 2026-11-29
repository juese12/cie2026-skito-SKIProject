read_liberty $::env(PPA_LIBERTY)
read_verilog $::env(PPA_MAPPED)
link_design VimacMeasured
create_clock -name clk -period 10 [get_ports clock]
set data_inputs [all_inputs -no_clocks]
set_input_delay -clock clk 0.20 $data_inputs
set_input_transition 0.05 $data_inputs
set_output_delay -clock clk 0.20 [all_outputs]
set_load 5.0 [all_outputs]
check_setup -verbose

source $::env(PPA_STAGE_PINS)
proc cell_pins {cells port} {
    set names {}
    foreach cell $cells {lappend names $cell/$port}
    set pins [get_pins $names]
    if {[llength $pins] != [llength $cells]} {error "incomplete pin set for $port"}
    return $pins
}
proc fix_bus {bus width value} {
    for {set bit 0} {$bit < $width} {incr bit} {
        set_case_analysis [expr {($value >> $bit) & 1}] [get_ports [format {%s[%d]} $bus $bit]]
    }
}
proc stage_setup {label input output} {
    puts "PPA_STAGE $label"
    report_checks -from $input -to $output -path_delay max -format full_clock_expanded -digits 5
}

set mode $::env(PPA_SEW16)
foreach bus {io_in_bits_ctrl_fuOpType io_in_bits_ctrlPipe_1_fuOpType io_in_bits_ctrlPipe_2_fuOpType} {
    fix_bus $bus 9 0x160
}
foreach bus {io_in_bits_ctrl_vpu_vsew io_in_bits_ctrlPipe_2_vpu_vsew} {
    fix_bus $bus 2 $mode
}

set operands [get_ports {io_in_bits_data_src_0* io_in_bits_data_src_1*}]
set output_data [get_ports io_out_bits_res_data*]
set product_d [cell_pins $product_cells D]
set product_ck [cell_pins $product_cells CK]
set sum_d [cell_pins $sum_cells D]
set sum_ck [cell_pins $sum_cells CK]
stage_setup input_to_product $operands $product_d
stage_setup product_to_sum $product_ck $sum_d
stage_setup mode_to_result [cell_pins $mode_cells CK] $output_data

# Conditioning the output bit-width is separate from reporting the select path.
set_case_analysis $mode [cell_pins $mode_cells Q]
set_case_analysis [expr {!$mode}] [cell_pins $mode_cells QN]
stage_setup sum_to_result $sum_ck $output_data
