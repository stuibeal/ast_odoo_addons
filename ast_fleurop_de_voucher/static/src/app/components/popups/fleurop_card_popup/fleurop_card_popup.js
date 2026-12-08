import { Component, onMounted, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { useAutofocus } from "@web/core/utils/hooks";

export class FleuropCardPopup extends Component {
    static template = "ast_fleurop_de_voucher.FleuropCardPopup";
    static components = { Dialog };

    static props = {
        title: String,
        getPayload: Function,
        close: Function,
        mode: { type: String, optional: true },
        dueAmountCent: { type: Number, optional: true },
    };

    setup() {
        this.pos = usePos();
        this.inputRef = useAutofocus({refName: "cardInput",});

        this.state = useState({
            cardTypes: [],
            cardType: "01",
            cardId: "",
            ean: "",
            loading: false,
            error: "",
            result: null,
            amount: "",
        });

        onMounted(async () => {
            await this.loadCardTypes();
        });
    }

    async loadCardTypes() {
        this.state.loading = true;
        this.state.error = "";

        try {
            this.state.cardTypes = await this.pos.data.call(
                "pos.config",
                "fleurop_get_card_types",
                [[this.pos.config.id]]
            );

            if (!this.state.cardTypes.some(
                (card) => card.type === "01"
            )) {
                this.state.cardType =
                    this.state.cardTypes[0]?.type || "";
            }
        } catch (error) {
            this.state.error = this.getErrorMessage(error);
        } finally {
            this.state.loading = false;
        }
    }

    getErrorMessage(error) {
        return error.data?.message
            || error.message
            || "Fleurop-Kommunikationsfehler";
    }

    resetResult() {
        this.state.result = null;
        this.state.amount = "";
        this.state.error = "";
    }

    getCardData(key) {
        const data = this.state.result?.bonusCardData || [];

        for (const entry of data) {
            if (Object.hasOwn(entry, key)) {
                return entry[key];
            }
        }

        return "";
    }

    get isExpired() {
        const expiry = this.getCardData("Ablaufdatum");

        if (!expiry || !/^\d{2}\.\d{2}\.\d{4}$/.test(expiry)) {
            return false;
        }

        const [day, month, year] = expiry.split(".").map(Number);

        const expiryDate = new Date(year, month - 1, day);

        const today = new Date();
        today.setHours(0, 0, 0, 0);

        return expiryDate < today;
    }

    formatCent(valueCent) {
        return (valueCent / 100).toFixed(2).replace(".", ",");
    }

    get bookingAction() {
        return this.state.result?.bookingAction || null;
    }

    get mode() {
        return this.props.mode || "sale";
    }

    get actionAllowed() {
        if (this.mode === "redeem") {
            return ["redeem", "redeem_type"].includes(
                this.bookingAction
            );
        }

        return ["sell", "recharge_type"].includes(
            this.bookingAction
        );
    }

    get maxRedeemCent() {
        return Math.max(
            0,
            Math.min(
                this.cardValueCent,
                this.props.dueAmountCent ?? 0
            )
        );
    }

    get remainderCent() {
        if (
            this.mode !== "redeem"
            || this.bookingAction !== "redeem"
        ) {
            return 0;
        }

        return Math.max(
            0,
            this.cardValueCent
                - (this.props.dueAmountCent ?? 0)
        );
    }

    get remainderValue() {
        return this.formatCent(this.remainderCent);
    }

    get cardValueCent() {
        return this.state.result?.valueCent ?? 0;
    }

    get cardValue() {
        return this.formatCent(this.cardValueCent);
    }

    get amountEditable() {
        return [
            "recharge_type",
            "redeem_type",
        ].includes(this.bookingAction);
    }

    get bookingLabel() {
        switch (this.bookingAction) {
            case "sell":
                return "Verkaufsbetrag";

            case "recharge_type":
                return "Aufladebetrag";

            case "redeem":
            case "redeem_type":
                return "Einlösebetrag";

            default:
                return "Buchungsbetrag";
        }
    }

    get amountCent() {
        const raw = String(this.state.amount).trim();

        if (!/^\d+(?:[.,]\d{1,2})?$/.test(raw)) {
            return null;
        }

        const [euros, cents = ""] = raw
            .replace(",", ".")
            .split(".");

        const value =
            Number(euros) * 100
            + Number(cents.padEnd(2, "0"));

        return Number.isSafeInteger(value) ? value : null;
    }

    get amountError() {
        if (!this.bookingAction) {
            return "";
        }

        const amount = this.amountCent;

        if (amount === null || amount <= 0) {
            return "Bitte einen gültigen Betrag eingeben.";
        }

        switch (this.bookingAction) {
            case "sell":
            case "redeem":
                if (amount !== this.cardValueCent) {
                    return "Der Festwert darf nicht verändert werden.";
                }
                break;

            case "recharge_type":
                if (amount < 500 || amount > 30000) {
                    return "Der Aufladebetrag muss zwischen "
                        + "5,00 € und 300,00 € liegen.";
                }
                break;

            case "redeem_type":
                if (amount > this.cardValueCent) {
                    return "Der Einlösebetrag übersteigt "
                        + "das vorhandene Guthaben.";
                }

                if (amount > this.maxRedeemCent) {
                    return "Der Einlösebetrag übersteigt "
                        + "den offenen Zahlungsbetrag.";
                }
                break;

            default:
                return "Unbekannte Buchungsaktion.";
        }

        return "";
    }

    get canConfirm() {
        return Boolean(
            this.state.result
            && this.bookingAction
            && this.actionAllowed
            && !this.state.loading
            && !this.state.error
            && !this.amountError
            && (
                this.mode !== "redeem"
                || this.props.dueAmountCent > 0
            )
        );
    }

    get remainingValue() {
        if (
            this.bookingAction !== "redeem_type"
            || this.amountError
        ) {
            return "";
        }

        return this.formatCent(
            this.cardValueCent - this.amountCent
        );
    }

    isActionAllowed(action) {
        const result = this.state.result;

        if (!result) {
            return false;
        }

        switch (action) {
            case "sell":
                return result.bookingAction === "sell";

            case "recharge":
                return result.bookingAction === "recharge_type";

            case "redeem":
                return ["redeem", "redeem_type"].includes(
                    result.bookingAction
                );

            case "check":
                return result.actionList?.some(
                    (entry) =>
                        entry.action === "check" && entry.active
                ) || false;

            default:
                return false;
        }
    }

    async onCardKeydown(event) {
        if (event.key === "Enter") {
            event.preventDefault();

            if (this.state.cardType === "03" && !this.state.ean) {
                return;
            }

            await this.readCard();
        }
    }

    async readCard() {
        if (this.state.loading) {
            return;
        }

        this.resetResult();

        const cardId = this.state.cardId.trim();
        const cardType = this.state.cardType;
        const ean = this.state.ean.trim();

        if (!cardId) {
            this.state.error = "Bitte Gutscheinnummer eingeben.";
            return;
        }

        if (cardType === "03" && !ean) {
            this.state.error = "Bitte EAN eingeben.";
            return;
        }

        this.state.loading = true;

        try {
            this.state.result = await this.pos.data.call(
                "pos.config",
                "fleurop_read_card",
                [
                    [this.pos.config.id],
                    cardId,
                    cardType,
                    ean,
                ]
            );

            if (!this.actionAllowed) {
                this.state.error = this.mode === "redeem"
                    ? "Dieser Gutschein kann nicht eingelöst werden."
                    : "Dieser Gutschein kann nicht verkauft werden.";
                return;
            }

            if (this.bookingAction === "recharge_type") {
                this.state.amount = "";
            } else if (this.bookingAction === "redeem_type") {
                this.state.amount = this.formatCent(
                    this.maxRedeemCent
                );
            } else {
                this.state.amount = this.cardValue;
            }

        } catch (error) {
            this.state.error = this.getErrorMessage(error);
        } finally {
            this.state.loading = false;
        }
    }

    confirm() {
        if (!this.canConfirm) {
            return;
        }

        const result = this.state.result;

        this.props.getPayload({
            cardId: result.cardId,
            cardType: result.cardType,
            ean: result.ean,
            isFlexible: result.isFlexible,
            bookingAction: this.bookingAction,
            valueCent: this.cardValueCent,
            amountCent: this.amountCent,
            remainderCent: this.remainderCent,
        });

        this.props.close();
    }

    close() {
        this.props.close();
    }
}