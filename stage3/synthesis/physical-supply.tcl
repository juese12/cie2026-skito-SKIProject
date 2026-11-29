# Attach cells inserted after the initial PDN step and audit the result.
read_db $::env(PPA_AUDIT_DB)
set block [ord::get_db_block]

proc audit_supply {label block} {
    set failures 0
    foreach supply {VDD VSS} {
        set expected [$block findNet $supply]
        if {$expected eq "NULL" || ![$expected isSpecial]} {
            error "Missing special supply net $supply"
        }
        set checked 0
        set open 0
        set wrong 0
        foreach inst [$block getInsts] {
            set term [$inst findITerm $supply]
            if {$term eq "NULL"} {continue}
            incr checked
            set connection [$term getNet]
            if {$connection eq "NULL"} {
                incr open
            } elseif {$connection ne $expected} {
                incr wrong
            }
        }
        puts "PPA_SUPPLY $label $supply $checked $open $wrong"
        incr failures [expr {$open + $wrong}]
    }
    return $failures
}

audit_supply before $block
global_connect
if {[audit_supply after $block]} {error "Not all standard-cell supply pins are connected"}
if {![design_is_routed]} {error "Signal routing is incomplete"}
write_db routed-connected.odb
write_def routed-connected.def
puts "PPA_SUPPLY_COMPLETE"
