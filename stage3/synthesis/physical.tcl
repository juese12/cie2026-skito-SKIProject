# Run from an empty results directory. Each database is a restart point.
set script_dir [file dirname [file normalize [info script]]]
set platform $::env(PPA_PLATFORM)
set tech_lef $platform/lef/NangateOpenCellLibrary.tech.lef
set cell_lef $platform/lef/NangateOpenCellLibrary.macro.mod.lef
set sdc $script_dir/physical.sdc
set_thread_count $::env(PPA_THREADS)
read_liberty $platform/lib/NangateOpenCellLibrary_typical.lib

if {$::env(PPA_START) eq "floorplan"} {
    read_lef $tech_lef
    read_lef $cell_lef
    read_verilog input.v
    link_design VimacMeasured
    read_sdc $sdc
    initialize_floorplan -die_area {0 0 500 500} -core_area {10 10 490 490} \
        -site FreePDK45_38x28_10R_NP_162NW_34O
    source $platform/make_tracks.tcl
    source $platform/global_connect.tcl
    global_connect

    # Assign the same pin name to the same side and track in both designs.
    array set pins {left {} right {} bottom {} top {}}
    foreach port [get_ports *] {
        set name [get_full_name $port]
        if {$name eq "clock" || $name eq "reset"} {continue}
        if {[string match {io_in_bits_data_src_*} $name]} {
            lappend pins(left) $name
        } elseif {[string match {io_out_*} $name] && $name ne "io_out_ready" || $name eq "io_in_ready"} {
            lappend pins(right) $name
        } elseif {[string match {io_in_bits_dataPipe_*} $name]} {
            lappend pins(bottom) $name
        } else {
            lappend pins(top) $name
        }
    }
    foreach {side step} {left 1.20 right 2.50 bottom 1.55 top 2.00} {
        set distance 15.0
        foreach name [lsort -dictionary $pins($side)] {
            if {$distance >= 480} {error "Pin group $side does not fit"}
            switch -- $side {
                left   {set layer metal5; set position [list 0 $distance]}
                right  {set layer metal5; set position [list 500 $distance]}
                bottom {set layer metal6; set position [list $distance 0]}
                top    {set layer metal6; set position [list $distance 500]}
            }
            place_pin -pin_name $name -layer $layer -location $position -force_to_die_boundary
            set distance [expr {$distance + $step}]
        }
    }
    place_pin -pin_name clock -layer metal6 -location {250 500} -force_to_die_boundary
    place_pin -pin_name reset -layer metal6 -location {254 500} -force_to_die_boundary
    write_pin_placement floorplan-pins.tcl

    set ::env(TAP_CELL_NAME) TAPCELL_X1
    source $platform/tapcell.tcl
    source $platform/grid_strategy-M1-M4-M7.tcl
    pdngen
    repair_tie_fanout -separation 0 LOGIC0_X1/Z
    repair_tie_fanout -separation 0 LOGIC1_X1/Z
    write_db floorplan.odb
} else {
    read_db $::env(PPA_START).odb
    read_sdc $sdc
}

source $platform/setRC.tcl
set ::env(MIN_ROUTING_LAYER) metal2
set ::env(MIN_CLK_ROUTING_LAYER) metal4
set ::env(MAX_ROUTING_LAYER) metal10
source $platform/fastroute.tcl

if {$::env(PPA_START) eq "floorplan"} {
    puts "PPA_PHASE placement"
    global_placement -density 0.50 -timing_driven -routability_driven
    estimate_parasitics -placement
    repair_design
    detailed_placement
    check_placement -verbose
    write_db placed.odb
}

if {$::env(PPA_START) in {floorplan placed}} {
    puts "PPA_PHASE clock_tree"
    clock_tree_synthesis -buf_list {CLKBUF_X1 CLKBUF_X2 CLKBUF_X3} -root_buf CLKBUF_X3
    set_propagated_clock [all_clocks]
    estimate_parasitics -placement
    repair_timing -setup -setup_margin 0.05
    repair_timing -hold -hold_margin 0.03
    detailed_placement
    check_placement -verbose
    write_db clocked.odb
}

if {$::env(PPA_START) in {floorplan placed clocked}} {
    puts "PPA_PHASE global_route"
    set_propagated_clock [all_clocks]
    global_connect
    global_route -guide_file route.guide -congestion_iterations 50
    estimate_parasitics -global_routing
    write_db global.odb
}

set_propagated_clock [all_clocks]
if {$::env(PPA_START) ne "routed"} {
    puts "PPA_PHASE detailed_route"
    set block [ord::get_db_block]
    foreach name {zero_ one_} {
        set net [$block findNet $name]
        if {$net eq "NULL" || [$net isSpecial]} {continue}
        if {[llength [$net getITerms]] || [llength [$net getBTerms]]} {
            error "Unexpected connected constant net $name"
        }
        odb::dbNet_destroy $net
        puts "PPA_REMOVED_EMPTY_NET $name"
    }
    detailed_route -output_drc route-drc.rpt -output_guide_coverage route-coverage.csv \
        -droute_end_iter 64 -or_seed 42 -verbose 1
    if {![design_is_routed]} {error "Design is not fully routed"}
    write_db routed.odb
    write_def routed.def
    write_verilog routed.v
}

puts "PPA_PHASE extraction"
extract_parasitics -ext_model_file $platform/rcx_patterns.rules
write_spef routed.spef
read_spef routed.spef

puts "PPA_PHASE final_report"
report_design_area
report_worst_slack -max -digits 5
report_worst_slack -min -digits 5
report_tns -max -digits 5
report_tns -min -digits 5
report_clock_skew -setup -digits 5
report_clock_skew -hold -digits 5
check_setup -verbose
report_checks -path_delay max -format full_clock_expanded -digits 5 > final-setup.rpt
report_checks -path_delay min -format full_clock_expanded -digits 5 > final-hold.rpt
report_wire_length -detailed_route -summary
puts "PPA_PHASE complete"
