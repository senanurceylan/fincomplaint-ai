"""Yalnızca kod yolu denemesi için: indirme gerektirmeyen küçük bir WordPiece tokenizer (bilimsel sonuç üretmez)."""
import string

WORDS = ("the my i and to a of was credit report account bank loan mortgage card debt payment company "
         "they not on for have this in me is that it with fraud late fee charged money collection").split()


def tiny_tokenizer():
    from transformers import BertTokenizerFast
    vocab = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"] + WORDS
    vocab += list(string.ascii_lowercase + string.digits + string.punctuation)
    vocab += ["##" + c for c in string.ascii_lowercase + string.digits]
    return BertTokenizerFast(vocab={w: i for i, w in enumerate(dict.fromkeys(vocab))}, do_lower_case=True)
