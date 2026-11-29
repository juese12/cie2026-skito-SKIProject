# PPA_LIBERTY, PPA_TOP and PPA_VARIANT are supplied by the caller.
read_liberty $::env(PPA_LIBERTY)
read_verilog mapped.v
link_design $::env(PPA_TOP)
create_clock -name clk -period 10 [get_ports clock]
set data_inputs [all_inputs -no_clocks]
set_input_delay -clock clk 0.20 $data_inputs
set_input_transition 0.05 $data_inputs
set_output_delay -clock clk 0.20 [all_outputs]
set_load 5.0 [all_outputs]
check_setup -verbose

proc report_setup {section args} {
    puts "PPA_PATH $section"
    report_checks -path_delay max -format full_clock_expanded -digits 5 {*}$args
}

report_setup overall
report_setup register_to_register -from [all_registers -clock_pins] -to [all_registers -data_pins]

proc select_op {code} {
    foreach bus {io_in_bits_ctrl_fuOpType io_in_bits_ctrlPipe_1_fuOpType io_in_bits_ctrlPipe_2_fuOpType} {
        for {set index 0} {$index < 9} {incr index} {
            set port [get_ports [format {%s[%d]} $bus $index]]
            set_case_analysis [expr {($code >> $index) & 1}] $port
        }
    }
}

if {$::env(PPA_TOP) eq "VimacMeasured"} {
    set data_out [get_ports {io_out_bits_res_data*}]
    select_op 0x60
    report_setup ordinary_vmul_result -to $data_out
    if {$::env(PPA_VARIANT) eq "vimac_current"} {
        select_op 0x160
        report_setup vdot_result -to $data_out
    }
}
