
# how to use
1. drop your list of domain in 1_candidate_domains.txt
2. run main.sh
3. when the script pauses, weed out the domains you don't like from 2_no_dns_domains.txt 
4. press "y" on the script and see 
5. see the final reaults in 3_available_domains.txt

# Nerd talk
use a virtual environment

pip install dnspython requests python-whois

python check_domains.py --input candidate_domains.txt --output results.csv
