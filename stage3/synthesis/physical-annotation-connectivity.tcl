# Check whether the drivers omitted from SPEF feed any placed cell or output.
set block [ord::get_db_block]
set report [open parasitics-drivers.log]
set counts [dict create no_net 0 no_sink 0 with_sink 0 unmapped 0]
while {[gets $report line] >= 0} {
    if {[regexp {^Found ([0-9]+) unannotated drivers} $line unused reported]} {continue}
    if {![regexp {^ (\S+)$} $line unused name]} {continue}
    if {[string first "/" $name] >= 0} {
        set term [$block findITerm $name]
    } else {
        set term [$block findBTerm $name]
    }
    if {$term eq "NULL"} {
        dict incr counts unmapped
        puts "Unmapped driver: $name"
        continue
    }
    set net [$term getNet]
    if {$net eq "NULL"} {
        dict incr counts no_net
        continue
    }
    set sinks 0
    foreach iterm [$net getITerms] {
        if {[[$iterm getMTerm] getIoType] in {INPUT INOUT}} {incr sinks}
    }
    foreach bterm [$net getBTerms] {
        if {[$bterm getIoType] in {OUTPUT INOUT}} {incr sinks}
    }
    if {$sinks} {
        dict incr counts with_sink
        puts "Driver feeding $sinks sinks: $name ([$net getName])"
    } else {
        dict incr counts no_sink
    }
}
close $report
puts "PPA_ANNOTATION_CONNECTIVITY $counts"
if {![info exists reported] || [tcl::mathop::+ {*}[dict values $counts]] != $reported} {
    error "Unannotated-driver list does not match the reported total"
}
