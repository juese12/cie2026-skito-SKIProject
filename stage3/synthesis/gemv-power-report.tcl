# Use the actual routed design, including CTS cells and extracted net loads.
set script_dir [file dirname [file normalize [info script]]]
set_thread_count 2
read_liberty $::env(PPA_LIBERTY)
read_db $::env(PPA_ROUTED_DB)
read_sdc $script_dir/physical.sdc
set_propagated_clock [all_clocks]
read_spef $::env(PPA_SPEF)
read_saif -scope TOP/VimacMeasured $::env(PPA_SAIF)
report_activity_annotation
report_activity_annotation -report_unannotated > $::env(PPA_ACTIVITY_AUDIT)

# CTS can insert cells with intentionally unconnected dummy load outputs.
# Every signal-connected pin must have measured activity.
set block [ord::get_db_block]
set report [open $::env(PPA_ACTIVITY_AUDIT)]
set open_outputs 0
while {[gets $report line] >= 0} {
    if {[regexp {^unannotated\s+(\d+)$} $line unused reported]} {continue}
    if {![regexp {^ (\S+)$} $line unused name]} {continue}
    set term [$block findITerm $name]
    if {$term eq "NULL" || [$term getNet] ne "NULL" || [[$term getMTerm] getIoType] ne "OUTPUT"} {
        error "Missing activity on a connected or unidentified pin: $name"
    }
    incr open_outputs
}
close $report
# OpenSTA counts top-level supply ports in its total and omits them from the pin list.
set supply_ports 0
foreach port [$block getBTerms] {
    if {[$port getSigType] in {POWER GROUND}} {incr supply_ports}
}
if {![info exists reported] || $reported != $open_outputs + $supply_ports} {
    error "Activity coverage list does not match the reported total"
}
puts "PPA_UNANNOTATED_OPEN_OUTPUTS $open_outputs"
puts "PPA_UNANNOTATED_SUPPLY_PORTS $supply_ports"
report_power -digits 8
puts "PPA_GEMV_ENERGY_COMPLETE"
