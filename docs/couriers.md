# Cash on delivery: courier terms by country

One row is enough: `grep '^| RO |' docs/couriers.md`. Steps: `rb.cod`.
List prices of one courier each, mostly before tax: a start for asking, not your price. Refused = refused or returned cash orders; many of these rates are vendor claims (`show <id>`). "ask" = nobody could source it.

| Country | Parcel | Cash fee | Refused | Way back | Days to cash |
|---|---|---|---|---|---|
| EG | 75 EGP Cairo, 95 Delta [F:ideliver.cairo.delivery.fee.eg] [F:ideliver.delta.delivery.fee.eg] | ask | 25 to 35% [F:cod.rto.rate.eg] | seller pays [F:bosta.refused.shipping.liability.eg] | 3 to 7 [F:cod.remittance.cycle.eg], next day at Bosta [F:bosta.remittance.next-day.eg] |
| SA | 26 SAR [F:zambeel.delivery-fee.sa] | 3 to 14 SAR over ten couriers, middle 7 [F:sa.cod.fee.oto.max]; 4 iMile [F:oto.imile.cod.fee.sa], 8 SAR + 2% SMSA [F:smsa.salla.cod.fee.sa] | 15 to 25% [F:cod.rto.rate.sa] | 7.5 SAR [F:zambeel.return-fee.sa] | 2 to 5 [F:cod.remittance.cycle.eg] |
| AE | 20 AED [F:zambeel.delivery-fee.ae] | 2.5% [F:ae.cod.fee.quiqup], 1.5 to 3% [F:ae.cod.fee.market.samvertex] | 10 to 18% [F:cod.rto.rate.ae], 20% [F:ae.cod.rto.samvertex] | 5 AED at Zambeel [F:zambeel.return-fee.ae], the whole delivery fee at Quiqup [F:ae.cod.return_fee.quiqup] | 1 to 3 [F:cod.remittance.cycle.eg] |
| KW | 2.6 KWD [F:zambeel.delivery-fee.kw] | ask | ask | 1.26 KWD [F:zambeel.return-fee.kw] | ask |
| BH | 1.3 BHD, old card [F:bh.courier.ubex.5kg] | free [F:bh.courier.ubex.cod_fee] | 20 to 40% [F:bh.cod.rto.egrow] | 1.2 BHD [F:bh.courier.ubex.return] | ask |
| OM | ask | ask | 10 to 15% [F:om.cod.rto.easysell] | ask | weekly or every two weeks [F:om.cod.remit] |
| JO | 2 JOD Amman, 3 outside [F:jo.courier.wakilni.amman] [F:jo.courier.wakilni.outside_amman] | 3 to 5% Aramex [F:jo.cod.fee.aramex] | 10 to 15% [F:jo.cod.rto.easysell], 15 to 30% [F:jo.cod.rto.egrow] | free after a second attempt [F:jo.courier.wakilni.failed] | weekly [F:jo.courier.wakilni.remit] |
| IQ | 5,000 IQD in one governorate [F:iq.ship.same_governorate.2023], 8,000 between [F:iq.ship.interprovince.2026-10] | ask | 25 to 30% [F:iq.cod.rto.vendor] | ask | ask |
| DZ | 400 to 700 DZD, estimate [F:dz.ship.yalidine.estimate] | ask | 15 to 25% local goods [F:dz.cod.return.local_goods], 25 to 35% average [F:dz.cod.return.vendor] | 200 to 300 DZD [F:dz.cod.return_fee.estimate]; free up to 20% returns at one courier [F:dz.cod.return.maystro] | 5 to 10 working days [F:dz.cod.payout] |
| TN | 5.99 to 8.56 TND [F:tn.ship.intigo] | 3 TND a payout [F:tn.cod.fee.intigo] | 30% [F:tn.cod.refusal.tayara], 15 to 30% [F:tn.cod.return.blog] | free up to 10% returns [F:tn.cod.return_fee.intigo] | ask |
| LY | 10 to 25 LYD [F:ly.ship.range.mdm] | ask | 40%: 60% delivered [F:ly.cod.delivery_rate.mdm] | ask | weekly [F:ly.cod.payout.mdm] |
| RO | 27.83 RON door, 1 kg [F:ro.delivery.cargus.1kg]; 17.99 RON locker [F:ro.delivery.easybox.s] | 3% Sameday [F:ro.cod.fee.sameday.2026], 0.9% FANbox [F:ro.cod.fee.fanbox.2026], 8.47 RON Cargus [F:ro.cod.fee.cargus] | 11%, later returns included [F:ro.cod.return.2025] | 24.20 RON, price of a consumer return [F:ro.return.fee.cargus] | ask |
| GR | 13.37 EUR counter price, 2 kg [F:gr.delivery.acs.2kg.counter] | 4.90 EUR [F:gr.cod.fee.acs] | 4.9% of all orders not collected [F:gr.parcel.uncollected.2024] | ask | ask |
| HU | 3,140 HUF door [F:hu.delivery.mpl.home.2kg], 1,293 HUF locker [F:hu.delivery.foxpost.locker.2kg] | 590 HUF up to 50,000 [F:hu.cod.fee.mpl] | 1 to 5% of all orders [F:hu.parcel.uncollected.2024] | ask | ask |
| BG | 3.62 EUR door [F:bg.delivery.sameday.home.1kg], 2.70 EUR locker [F:bg.delivery.sameday.locker.1kg] | 1.2%, at least 0.31 EUR [F:bg.cod.fee.sameday.pct]; 2.4%, at least 0.61 EUR at Speedy [F:bg.cod.fee.speedy.min] | ask | 100% of the way out [F:bg.return.fee.sameday.pct] | ask |
| CZ | 189 CZK door [F:cz.delivery.ppl.home.2kg], 68 CZK pickup [F:cz.delivery.ppl.pickup.2kg] | 46 CZK [F:cz.cod.fee.ppl] | 7.5% [F:cz.cod.refused.dpd.2023], 20% in one shop [F:cz.cod.uncollected.vif.2026] | ask | ask |
| TR | ask | at least 8 to 12 TRY at Aras [F:tr.cod.fee.aras.minimum] | ask | one more way out [F:tr.cod.return.two_ways] | ask |
| MA | ask | mostly none printed, 12 MAD at one [F:ma.cod.fee.amana] | 20 to 35% [F:ma.cod.rto.egrow] | free at two [F:ma.cod.return.sendit] [F:ma.cod.return.forcelog], 5 to 10 MAD at one [F:ma.cod.return.coliaty] | ask |
| NG | 3 to 5 USD Lagos, cash fee inside [F:ng.delivery.lagos.easysell] | in the parcel price [F:ng.delivery.lagos.easysell] | 15 to 20% fail [F:ng.cod.failure.easysell] | ask | ask |
| IN | ask | 35 INR [F:in.cod.fee.delhivery] | 37.51% [F:cod.rto.rate.in] | 32 to 90 INR to the courier [F:in.cod.return_fee.2026], 350 INR in all [F:rto.cost.per.order.in] | ask |
| PK | 260 PKR post [F:pk.ship.pakpost.1kg] | 50 PKR at Markaz [F:markaz.cod.fee] | 18 to 20% [F:pk.cod.rto] | free at Leopards retail [F:pk.cod.return.leopards_retail] | ask |
| BD | 70 BDT city, 130 country [F:bd.ship.paperfly.city] [F:bd.ship.paperfly.national] | 1% [F:bd.cod.fee.steadfast] | 20 to 30% [F:bd.cod.rto.easysell] | free at Steadfast [F:bd.cod.return_fee.steadfast] | 2 to 3 in Dhaka, 7 to 10 rural [F:bd.cod.payout] |
| LK | 450 LKR [F:lk.ship.exclusivelines] | ask | 15 to 25% [F:lk.cod.rto.vendor] | ask | ask |
| ID | 15,000 IDR, 1 kg [F:id.ship.jne.sub_jkt.1kg] | 4 to 6% [F:id.cod.fee.biteship] | 8 to 9% [F:id.cod.rts.kiriminaja], 15 to 20% [F:id.cod.rts.sea] | half of the way out at JNE [F:id.cod.return_fee.jne], all of it at J&T [F:id.cod.return_fee.jnt], free at others [F:id.cod.return_fee.free] | ask |
| PH | 115 to 195 PHP [F:ph.ship.jt.manila.1kg] [F:ph.ship.jt.mindanao.1kg] | ask | 30 to 40% on the islands [F:ph.cod.rto.islands] | ask | 7 to 10 working days [F:ph.cod.remit.jt] |
| VN | 22,000 to 32,000 VND [F:vn.ship.ghtk.same_province] [F:vn.ship.ghtk.far_region] | 5,500 VND a payout [F:vn.cod.fee.ghtk] | 25 to 30% [F:vn.cod.refusal.2026] | 50% of the way out [F:vn.cod.return_fee.ghtk] | ask |
| TH | 30 to 40 THB [F:th.ship.flash.bkk.1kg] [F:th.ship.flash.provinces.1kg] | 3%, at least 15 THB [F:th.cod.fee.flash] | ask | ask | held 5 days by law [F:th.cod.hold] |
| MY | 5.42 MYR [F:my.ship.jt.peninsular] | 4 MYR or 3% [F:my.cod.fee.ninjavan] | 15 to 20% above prepaid [F:my.cod.return.gap] | ask | weekly [F:my.cod.remit.ninjavan] |
| MX | 120 to 180 MXN [F:mx.courier.estafeta.1kg] | 2 to 5% [F:mx.cod.fee.dropi] | 15 to 30%: 70 to 85% delivered [F:mx.cod.delivery_rate] | ask | 2 to 7 working days [F:mx.cod.remit.dropi] |
| CO | 17,000 COP [F:co.ship.envia.national.1kg] | 3 to 5% [F:co.cod.fee.interrapidisimo] | 30 to 40% [F:co.cod.return.2026] | ask | 3 to 5 working days [F:co.cod.remit.interrapidisimo] |
| PE | 10 to 18 PEN Lima [F:pe.ship.dropi.lima] | 2 to 5% [F:pe.cod.fee.range] | 30 to 40% [F:pe.cod.return.2026] | 50 to 100% of the way out [F:pe.cod.return_fee.range] | 3 to 7 working days [F:pe.cod.payout] |
| AR | 2 to 5 USD Buenos Aires [F:ar.ship.freight.range] | 2 to 5% [F:ar.cod.fee.dropi] | 35 to 45% [F:ar.cod.return.2026] | ask | 2 to 7 working days [F:ar.cod.payout] |
| CL | 5,600 CLP, 2 kg [F:cl.ship.bluexpress.2kg] | ask | 20 to 30% [F:cl.cod.return.2026] | ask | ask |
| KE | 250 to 500 KES Nairobi [F:ke.ship.g4s.nairobi] | ask | 22% [F:ke.cod.failure.2026] | ask | ask |
| GH | 15 to 30 GHS Accra [F:gh.ship.rider.accra], 60 to 120 between cities [F:gh.ship.intercity] | ask | 20 to 30% [F:gh.cod.failure.2026] | 20 GHS a failed run [F:gh.cod.failed_run.fee] | ask |

MA and QA: cash markets in the model with no sourced courier terms; NG: a parcel price only [F:ng.ship.gigl.lagos.1kg]. Put the couriers' written answers into `state/`.
