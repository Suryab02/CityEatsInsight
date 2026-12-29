

def test_tidy_name_fixes_casing_and_drops_the_city():
    from pipeline.text import tidy_name
    city = {"kochi", "cochin"}
    assert tidy_name("hot box", ["hot box", "HotBox"], city) == "Hot Box"
    assert tidy_name("NOORIYA", ["NOORIYA", "Nooriya"], city) == "Nooriya"
    assert tidy_name("b for biriyani") == "B for Biriyani"
    assert tidy_name("Samridhi kochi", [], city) == "Samridhi"
    assert tidy_name("TBJ", ["Tbj"]) == "TBJ"
    assert tidy_name("HotBox") == "HotBox"
    assert tidy_name("Hotel Kochi", [], city) == "Hotel Kochi"  # nothing left to name it
    assert tidy_name("saravana bhavan", ["Saravana Bhavan", "saravana bhavan"]) == "Saravana Bhavan"


def test_packaged_brands_are_not_places():
    from pipeline.text import is_packaged_brand
    assert is_packaged_brand("Amul") and is_packaged_brand("Arun Ice Creams") and is_packaged_brand("Kwality Walls")
    assert not is_packaged_brand("Paradise") and not is_packaged_brand("Amul Dosa Corner")


def test_malls_and_cinemas_are_not_eateries():
    from pipeline.text import is_not_an_eatery
    assert is_not_an_eatery("Lulu Mall") and is_not_an_eatery("PVR") and is_not_an_eatery("Inox Cinemas")
    assert is_not_an_eatery("Amul")
    assert not is_not_an_eatery("Green Park") and not is_not_an_eatery("Fish Market Restaurant")
    assert not is_not_an_eatery("Mall Road Dhaba")
